"""Closed trades grouped five ways (PERF-P0-011; D9c-2, D9c-3).

Every closed trade is in exactly one group of each breakdown, so groups add up to the total (spec 6
§7.4). Each row's figures come from `stats.figures`. Pure: callers pass (facts, result) pairs.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import date

from app.performance.stats import figures

SMALL = 10  # a group under this many trades is a small sample (spec 6 §12)
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
HOLDING = [
    ("same", "Same day"),
    ("1-5", "1-5 days"),
    ("6-20", "6-20 days"),
    ("21+", "Over 20 days"),
]
DIRECTIONS = [("long", "Long"), ("short", "Short")]


@dataclass(frozen=True)
class Facts:
    setup: tuple[str, str] | None  # (id, name)
    sector: str | None
    direction: str
    entry: date  # the exchange date of the first entry


def row(key, label, results):
    """A group's figures, as every breakdown and mistake row gives them."""
    shown = figures(results)
    counts = shown["counts"]
    return {
        "key": key,
        "label": label,
        "trades": counts["closed"],
        "wins": counts["wins"],
        "losses": counts["losses"],
        "breakEven": counts["breakEven"],
        "winRate": shown["winRate"],
        "net": shown["net"],
        "expectancy": shown["expectancy"],
        "averageR": shown["r"]["all"],
        "small": counts["closed"] < SMALL,
    }


def _holding(days):
    if days == 0:
        return "same"
    return "1-5" if days <= 5 else "6-20" if days <= 20 else "21+"


def _grouped(closed, key_of):
    groups = {}
    for facts, result in closed:
        groups.setdefault(key_of(facts, result), []).append(result)
    return groups


def breakdowns(trades):
    closed = [(f, r) for f, r in trades if r.result != "open"]

    setups = _grouped(closed, lambda f, _: f.setup)
    named = sorted((k for k in setups if k), key=lambda k: (k[1].lower(), k[0]))
    by_setup = [row(k[0], k[1], setups[k]) for k in named]
    if None in setups:
        by_setup.append(row(None, "No setup", setups[None]))

    # one sector whatever its capitals, as the sector limit sees it; shown as most often typed
    sectors = _grouped(closed, lambda f, _: f.sector and f.sector.casefold())
    spelled = Counter(f.sector for f, _ in closed if f.sector)
    shown = {}
    for name, _ in sorted(spelled.items(), key=lambda kv: (-kv[1], kv[0])):
        shown.setdefault(name.casefold(), name)
    by_sector = [row(shown[k], shown[k], sectors[k]) for k in sorted(k for k in sectors if k)]
    if None in sectors:
        by_sector.append(row(None, "Unassigned", sectors[None]))

    directions = _grouped(closed, lambda f, _: f.direction)
    weekdays = _grouped(closed, lambda f, _: f.entry.weekday())
    holding = _grouped(closed, lambda _, r: _holding(r.hold_days))
    return {
        "setup": by_setup,
        "sector": by_sector,
        "direction": [row(k, label, directions.get(k, [])) for k, label in DIRECTIONS],
        "weekday": [
            row(n, WEEKDAYS[n], weekdays.get(n, []))
            for n in range(7)
            if n < 5 or n in weekdays  # Monday to Friday always; a weekend day when used
        ],
        "holding": [row(k, label, holding.get(k, [])) for k, label in HOLDING],
    }
