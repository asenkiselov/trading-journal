"""Exit quality from daily bars (PERF-P1-002; D10c-4 to D10c-7). Pure, Decimal only.

While open: the best and worst price over every US trading day from the first entry to the last
exit, the entry and exit days included (a daily bar cannot tell before the fill from after it).
After the exit: the close on the 10th trading day after the last exit, against the average exit.
Every move is signed in the trade's favour: positive means the price went the trade's way.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.bars.needed import trading_days
from app.calendar import trading_days_after
from app.journal.views import number

AFTER_DAYS = 10
# a close this far from the entry is more likely a split in the bars than a real move (D10c-7)
SPLIT_GAP = Decimal("0.4")


def _state(name):
    # a new dict each time, so no two rows share one
    return {"state": name}


@dataclass(frozen=True)
class Bar:
    high: Decimal
    low: Decimal
    close: Decimal


@dataclass(frozen=True)
class Held:
    direction: str
    avg_entry: Decimal
    avg_exit: Decimal
    quantity: Decimal
    risk: Decimal | None  # the money at risk, only for a trade that counts for R
    first: date
    last: date


def _figure(held, price, base):
    move = price - base if held.direction == "long" else base - price
    percent = move / base
    r = move * held.quantity / held.risk if held.risk else None
    return {
        "state": "ok",
        "price": number(price, 6),
        "move": number(move, 6),
        "percent": number(percent, 4),
        "r": number(r, 4),
        # exact, for the averages; removed before a row is sent (see shown)
        "_percent": percent,
        "_r": r,
    }


def shown(row):
    """A row as it is sent: without the exact values kept for the averages."""
    return {
        key: (
            {k: v for k, v in value.items() if not k.startswith("_")}
            if isinstance(value, dict)
            else value
        )
        for key, value in row.items()
    }


def after_day(held):
    return trading_days_after(held.last, AFTER_DAYS)


def quality(held, bars, last_day):
    """`bars`: Bar by day; `last_day`: the last trading day whose session has closed."""
    days = list(trading_days(held.first, held.last))
    seen = [bars[d] for d in days if d in bars]
    if held.last > last_day:
        # the exit day's session has not closed: its bar cannot exist yet
        best_figure, worst_figure = _state("not_yet"), _state("not_yet")
    elif days and len(seen) == len(days):
        highest, lowest = max(b.high for b in seen), min(b.low for b in seen)
        best, worst = (highest, lowest) if held.direction == "long" else (lowest, highest)
        best_figure = _figure(held, best, held.avg_entry)
        worst_figure = _figure(held, worst, held.avg_entry)
    else:
        best_figure, worst_figure = _state("no_data"), _state("no_data")
    later = after_day(held)
    if later > last_day:
        after = _state("not_yet")
    elif later in bars:
        after = _figure(held, bars[later].close, held.avg_exit)
        seen = [*seen, bars[later]]
    else:
        after = _state("no_data")
    split = any(abs(b.close / held.avg_entry - 1) > SPLIT_GAP for b in seen)
    return {"best": best_figure, "worst": worst_figure, "after": after, "splitCheck": split}


FIGURES = ("best", "worst", "after")


def _average(values):
    return number(sum(values, Decimal(0)) / len(values), 4) if values else None


def summary(rows):
    """Averages over the trades that have each figure, and how many had none."""
    averages = {}
    for name in FIGURES:
        found = [row[name] for row in rows if row[name]["state"] == "ok"]
        with_r = [f["_r"] for f in found if f["_r"] is not None]
        states = [row[name]["state"] for row in rows]
        averages[name] = {
            "percent": _average([f["_percent"] for f in found]),
            "r": _average(with_r),
            "trades": len(found),
            "withR": len(with_r),
            "noData": states.count("no_data"),
            "notYet": states.count("not_yet"),
        }
    # by trade, and overlapping: a trade with data while open can miss its 10th day
    averages["counts"] = {
        "trades": len(rows),
        "withData": sum(1 for row in rows if row["best"]["state"] == "ok"),
        "noData": sum(1 for row in rows if any(row[n]["state"] == "no_data" for n in FIGURES)),
        "notYet": sum(1 for row in rows if any(row[n]["state"] == "not_yet" for n in FIGURES)),
    }
    return averages
