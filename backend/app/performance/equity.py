"""Equity curve and drawdown of one account (PERF-P0-010; D-017, D9b-4).

The value is the broker's, day by day, with the money put in or taken out that day. Drawdown is
measured on the time-weighted return, so a deposit is never a gain and a withdrawal never a loss:
(1 + return) / its highest so far − 1. Where the ledger finds the figures stop fitting together,
the curve ends and says on which day. Pure: takes the ledger's `returns` points.
"""

from decimal import Decimal

from app.journal.views import money, number

ONE = Decimal(1)


def equity(points):
    shown, deepest, broken_on = [], None, None
    peak = peak_day = None
    for point in points:
        if point.total is None:
            broken_on = point.broken or point.day
            break
        growth = ONE + point.total
        if peak is None or growth > peak:
            peak, peak_day = growth, point.day
        # taken to what is shown, so a drop too small to show is none at all
        drawdown = Decimal(number(growth / peak - ONE, 6)) + 0
        if drawdown < 0 and (deepest is None or drawdown < deepest[0]):
            deepest = (drawdown, peak_day, point.day)
        shown.append({
            "date": point.day.isoformat(), "value": money(point.value), "flow": money(point.flow),
            "return": number(point.total, 6), "drawdown": number(drawdown, 6),
            "approximate": point.approximate,
        })  # fmt: skip
    return {
        "points": shown,
        "deepest": deepest
        and {
            "drawdown": number(deepest[0], 6),
            "peak": deepest[1].isoformat(),
            "low": deepest[2].isoformat(),
        },  # fmt: skip
        "brokenOn": broken_on and broken_on.isoformat(),
    }
