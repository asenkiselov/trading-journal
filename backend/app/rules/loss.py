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


def _booked(facts, mine, start, moment):
    """Closed results less commissions and borrow fees, from `start` until just before the trade.

    Booked as on the Account screen: a commission when it is paid, a borrow fee on its day.
    """

    def counts(fill_id):
        at = facts.moment(fill_id)
        return at <= moment and event_day(at) >= start

    total = ZERO
    for other in facts.same_account(mine):
        if other is mine:
            continue
        sign = 1 if other.trade.direction == "long" else -1
        for tranche in other.trade.tranches:
            for entry in tranche.entries:
                if counts(entry.fill_id):
                    total -= entry.commission
            for match in tranche.matches:
                if counts(match.exit_fill_id):
                    total += sign * (match.exit_price - match.entry_price) * match.quantity
                    total -= match.exit_commission
    # the fee of the day itself is charged after it ends
    today = event_day(moment)
    return total - sum(
        (a for d, a in facts.borrow.get(mine.account, []) if start <= d < today), ZERO
    )


def loss_limit(facts, mine, period, limits):
    """`actual` is the loss in percent of the account value when the period began."""
    moment = facts.opened(mine)
    start = period_start(period, event_day(moment))
    lost = max(ZERO, -_booked(facts, mine, start, moment))
    limit = getattr(limits, f"loss_per_{period}")
    value = facts.account_value(mine, start)
    rule = RULES[period]
    return judge_percent(rule, moment.at, limit, lost, value, reached=True, value_day=start)


def pause(facts, mine):
    """`actual` is the hours since the last close, when that and the one before were losses."""
    moment = facts.opened(mine)
    hours = int(PAUSE.total_seconds() // 3600)
    closes = sorted(
        (closed, other.net_before(event_day(moment)))
        for other in facts.same_account(mine)
        if other is not mine and (closed := facts.closed(other)) and closed <= moment
    )
    latest = closes[-IN_A_ROW:]
    if len(latest) < IN_A_ROW or any(net >= 0 for _, net in latest):
        return Check("pauseAfterLosses", OK, moment.at, hours)
    since = moment.at - latest[-1][0].at
    status = BREAK if since < PAUSE else OK
    return Check("pauseAfterLosses", status, moment.at, hours, int(since.total_seconds() // 3600))
