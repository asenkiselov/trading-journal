"""Weeks and months of closed trades (PERF-P0-005, 006; D9b-1, D9b-2).

A trade belongs to the week and month of its exit date. A week runs Monday to Sunday and is named
by its Monday. Every period from the first to the current one is listed, newest first, empty ones
included. Each row's figures come from `stats.figures`, so they mean what they mean elsewhere.
Pure: callers pass (exit date, result) pairs of closed trades.
"""

from datetime import date, timedelta

from app.performance.stats import figures


def _monday(day):
    return day - timedelta(days=day.weekday())


def _month(day):
    return day.replace(day=1)


def _next_month(day):
    return (day.replace(day=28) + timedelta(days=4)).replace(day=1)


def _span(closed, today, first, start_of, step):
    days = [d for d, _ in closed] + ([first] if first else [])
    if not days:
        return []
    start, end = start_of(min(days)), start_of(max([today, *days]))
    periods = []
    while start <= end:
        periods.append(start)
        start = step(start)
    return periods[::-1]


def _grouped(closed, start_of):
    groups = {}
    for day, result in closed:
        groups.setdefault(start_of(day), []).append(result)
    return groups


def _row(results):
    shown = figures(results)
    counts = shown["counts"]
    return {
        "trades": counts["closed"],
        "wins": counts["wins"],
        "losses": counts["losses"],
        "breakEven": counts["breakEven"],
        "net": shown["net"],
        "winRate": shown["winRate"],
    }, shown


def weeks(closed, today, first=None):
    groups = _grouped(closed, _monday)
    rows = []
    for monday in _span(closed, today, first, _monday, lambda d: d + timedelta(days=7)):
        row, _ = _row(groups.get(monday, []))
        rows.append({"week": monday.isoformat(), **row})
    return rows


def months(closed, today, first=None):
    groups = _grouped(closed, _month)
    rows = []
    for start in _span(closed, today, first, _month, _next_month):
        row, shown = _row(groups.get(start, []))
        rows.append({"month": start.strftime("%Y-%m"), **row, "averageR": shown["r"]["all"]})
    return rows


def month_of(day: date):
    """The first and last day of the day's month."""
    start = _month(day)
    return start, _next_month(start) - timedelta(days=1)
