"""US stock market trading days (NYSE), worked out from the holiday rules (PLAN-P0-010).

Closures that are not regular holidays (a day of mourning, a storm) are not known.
"""

from datetime import date, timedelta
from functools import cache


def _nth_weekday(year, month, weekday, n):
    """The n-th `weekday` (Monday 0) of the month; n = -1 is the last."""
    if n > 0:
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _easter(year):
    """Western Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def _observed(day):
    """A Saturday holiday is kept on Friday, a Sunday one on Monday."""
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


@cache
def holidays(year):
    found = {
        _nth_weekday(year, 1, 0, 3),  # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),  # Washington's Birthday
        _easter(year) - timedelta(days=2),  # Good Friday
        _nth_weekday(year, 5, 0, -1),  # Memorial Day
        _observed(date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),  # Labor Day
        _nth_weekday(year, 11, 3, 4),  # Thanksgiving
        _observed(date(year, 12, 25)),
    }
    if year >= 2022:
        found.add(_observed(date(year, 6, 19)))  # Juneteenth
    # New Year on a Saturday is not kept on the Friday before (NYSE rule 7.2)
    new_year = date(year, 1, 1)
    if new_year.weekday() != 5:
        found.add(_observed(new_year))
    return frozenset(found)


def is_trading_day(day):
    return day.weekday() < 5 and day not in holidays(day.year)


def trading_days_after(day, n):
    """The n-th trading day after `day` (which itself does not count)."""
    while n > 0:
        day += timedelta(days=1)
        if is_trading_day(day):
            n -= 1
    return day
