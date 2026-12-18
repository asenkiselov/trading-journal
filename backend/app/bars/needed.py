"""Which daily bars the app still needs (API-P1-001; D10c-4). Pure."""

from datetime import datetime, time, timedelta

from app.calendar import is_trading_day
from app.journal.grouping import EASTERN

CLOSE = time(16, 0)


def last_complete_day(moment):
    """The latest US trading day whose regular session has closed at `moment`."""
    local = moment.astimezone(EASTERN)
    day = local.date()
    if not (is_trading_day(day) and local.time() >= CLOSE):
        day -= timedelta(days=1)
        while not is_trading_day(day):
            day -= timedelta(days=1)
    return day


def now():
    return datetime.now(EASTERN)


def trading_days(start, end):
    day = start
    while day <= end:
        if is_trading_day(day):
            yield day
        day += timedelta(days=1)


def missing(wanted, held, last_day):
    """`wanted`: (symbol, first day, last day) triples; `held`: (symbol, day) pairs already stored.

    Returns the missing trading days, merged into runs of consecutive trading days, per symbol.
    """
    days = {}
    for symbol, start, end in wanted:
        days.setdefault(symbol, set()).update(trading_days(start, min(end, last_day)))
    ranges = []
    for symbol in sorted(days):
        run = []
        for day in sorted(d for d in days[symbol] if (symbol, d) not in held):
            if run and _next_trading_day(run[-1]) != day:
                ranges.append(_range(symbol, run))
                run = []
            run.append(day)
        if run:
            ranges.append(_range(symbol, run))
    return ranges


def _next_trading_day(day):
    day += timedelta(days=1)
    while not is_trading_day(day):
        day += timedelta(days=1)
    return day


def _range(symbol, run):
    return {
        "symbol": symbol,
        "from": run[0].isoformat(),
        "to": run[-1].isoformat(),
        "days": len(run),
    }
