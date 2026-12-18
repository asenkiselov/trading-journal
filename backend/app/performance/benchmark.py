"""The S&P 500 line beside an account's curve (PERF-P1-001; D10c-2, D10c-3). Pure.

SPY's close as a return from the curve's first day. A day with no bar repeats the last close; with
no close on or before the first day there is no line.
"""

from bisect import bisect_right

from app.calendar import is_trading_day
from app.journal.views import number


def benchmark(days, closes):
    """`days`: the curve's days in order; `closes`: SPY close by day. Gives (line, missing)."""
    if not days:
        return [], 0
    known = sorted(closes)
    # a weekend or holiday on the curve has no bar to send, so it is not missing
    missing = sum(1 for day in days if is_trading_day(day) and day not in closes)

    def last_close(day):
        at = bisect_right(known, day)
        return closes[known[at - 1]] if at else None

    start = last_close(days[0])
    if start is None:
        return [None] * len(days), missing
    return [number(last_close(day) / start - 1, 6) for day in days], missing
