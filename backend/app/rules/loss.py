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


def loss_limit(facts, mine, period, limits):
    """`actual` is the loss in percent of the account value when the period began.

    Booked as on the Account screen: a commission when it is paid, a borrow fee on its day.
    """
    moment = facts.opened(mine)
    start = period_start(period, event_day(moment))
    lost = max(ZERO, -facts.booked(mine, start, moment))
    limit = getattr(limits, f"loss_per_{period}")
    value = facts.account_value(mine, start)
    rule = RULES[period]
    return judge_percent(rule, moment.at, limit, lost, value, reached=True, value_day=start)


def pause(facts, mine):
    """`actual` is the hours since the last close, when that and the one before were losses."""
    moment = facts.opened(mine)
    hours = int(PAUSE.total_seconds() // 3600)
    latest = facts.closes(mine, moment, IN_A_ROW)
    if len(latest) < IN_A_ROW or any(net >= 0 for _, net in latest):
        return Check("pauseAfterLosses", OK, moment.at, hours)
    since = moment.at - latest[-1][0].at
    status = BREAK if since < PAUSE else OK
    return Check("pauseAfterLosses", status, moment.at, hours, int(since.total_seconds() // 3600))
