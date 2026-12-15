"""Loss limits and the pause after losses, judged when a new trade opens (RUL-P0-012, 013)."""

from datetime import timedelta

from app.journal.results import ZERO
from app.rules.facts import BREAK, OK, Check, event_day, judge_percent

PAUSE = timedelta(hours=24)
IN_A_ROW = 2
RULES = {"day": "lossPerDay", "week": "lossPerWeek", "month": "lossPerMonth"}


def period_start(period, day):
    if period == "week":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1) if period == "month" else day


def lost_in(facts, account, period, moment, without=None):
    """(the day the period began, what was lost since); a gain is no loss.

    Booked as on the Account screen: a commission when it is paid, a borrow fee on its day.
    """
    start = period_start(period, event_day(moment))
    return start, max(ZERO, -facts.booked(account, start, moment, without))


def pause_until(facts, account, moment):
    """When the pause after two losing closes in a row ends, or None if there were none."""
    latest = facts.closes(account, moment, IN_A_ROW)
    if len(latest) < IN_A_ROW or any(net >= 0 for _, net in latest):
        return None
    return latest[-1][0].at + PAUSE


def loss_limit(facts, mine, period, limits):
    """`actual` is the loss in percent of the account value when the period began."""
    moment = facts.opened(mine)
    start, lost = lost_in(facts, mine.account, period, moment, without=mine)
    limit = getattr(limits, f"loss_per_{period}")
    value = facts.account_value(mine.account, start)
    rule = RULES[period]
    return judge_percent(rule, moment.at, limit, lost, value, reached=True, value_day=start)


def pause(facts, mine):
    """`actual` is the hours since the last close, when that and the one before were losses."""
    moment = facts.opened(mine)
    hours = int(PAUSE.total_seconds() // 3600)
    until = pause_until(facts, mine.account, moment)
    if until is None:
        return Check("pauseAfterLosses", OK, moment.at, hours)
    since = moment.at - (until - PAUSE)
    status = BREAK if moment.at < until else OK
    return Check("pauseAfterLosses", status, moment.at, hours, int(since.total_seconds() // 3600))
