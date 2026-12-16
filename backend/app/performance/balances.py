"""Monthly start and end balances of one account, and what moved them (PERF-P0-006; D9b-3).

Start is the broker's last value on or before the day before the month; end, the last value on or
before the month's last day (today, for the current month). Deposits, withdrawals and the trade net
are what moved between the days those two values are from. "Other" is what is left once those are
counted: open trades' gains and losses, interest, dividends and fees. Every figure is taken to the
cent first, so each month adds up exactly (spec 6 §7.3). A missing value gives None, never 0. Pure.
"""

from bisect import bisect_right
from datetime import timedelta
from decimal import Decimal

from app.journal.results import cents
from app.journal.views import money
from app.performance.periods import month_of

ZERO = Decimal(0)


def _to_cent(amount):
    return cents([amount])[0]


def monthly(months, values, flows, trades, today):
    """`months` are first days; `values` (day, value); `flows` (day, amount, out negative);
    `trades` (exit day, net) of the account's closed trades.

    What moved is counted between the days the start and end values are from, so the month adds
    up to the values it sits between: money dated after a month's last value (a Saturday, say)
    counts with the next month. In the current month, what moved after the broker's latest value
    is named as not yet valued instead of being hidden in "other".
    """
    known = sorted((d, v) for d, v in values if d <= today)
    days = [d for d, _ in known]
    moved = [(d, a) for d, a in [*flows, *trades] if d <= today]

    def value_on(day):
        at = bisect_right(days, day)
        return known[at - 1] if at else None

    def between(lo, hi, kind):
        return _to_cent(sum((a for d, a in kind if lo < d <= hi), ZERO))

    rows = []
    for first in months:
        _, last = month_of(first)
        before = first - timedelta(days=1)
        start, end = value_on(before), value_on(min(last, today))
        lo = start[0] if start else before
        # with no value since the start, nothing is placed in the month yet
        hi = max(end[0], lo) if end else min(last, today)
        in_flows = [(d, a) for d, a in flows if d <= today]
        deposits = between(lo, hi, [(d, a) for d, a in in_flows if a > 0])
        withdrawals = between(lo, hi, [(d, a) for d, a in in_flows if a < 0])
        net = between(lo, hi, [(d, a) for d, a in trades if d <= today])
        other = None
        if start is not None and end is not None:
            other = _to_cent(end[1]) - _to_cent(start[1]) - net - deposits - withdrawals
        waiting = None
        # only the month today is in; nothing that nets to 0.00 is named
        if first <= today <= last and end is not None:
            after = [a for d, a in moved if d > end[0]]
            waiting = _to_cent(sum(after, ZERO)) or None
        rows.append({
            "month": first.strftime("%Y-%m"),
            "start": money(start and _to_cent(start[1])),
            "end": money(end and _to_cent(end[1])),
            "endDate": end and end[0].isoformat(),
            "tradeNet": money(net), "deposits": money(deposits),
            "withdrawals": money(withdrawals), "other": money(other),
            "notYetValued": money(waiting),
        })  # fmt: skip
    return rows
