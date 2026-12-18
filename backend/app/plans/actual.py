"""A plan against what was done (PLAN-P1-001, D10da-5). Pure, Decimal only.

The plan's entry, stop and size beside the first entry of the trade: its average entry, its
original stop and its shares. Adds are listed, not compared. The entry's difference is signed in
the trade's favour, as exit quality is: plus means a better price than planned. A stop is compared
only when the rules can use it (set, confirmed, not an estimate, not disputed, on the right side);
otherwise `why` says what is wrong. Its distance is from its own entry: the plan's stop from the
planned entry, the trade's from the average entry; `widerBy` names a stop further away than
planned. Percents are fractions: of the planned entry, or of the planned distance.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from app.journal.views import number

PLACES = 6


@dataclass(frozen=True)
class Planned:
    entry: Decimal
    stop: Decimal
    shares: int | None


@dataclass(frozen=True)
class Done:
    avg_entry: Decimal
    shares: Decimal
    original_stop: Decimal | None  # only a stop the rules can use
    stop_why: str | None = None  # why there is none
    adds: list = field(default_factory=list)  # [(quantity, average entry)]


def _stop(planned, done):
    shown = {"planned": number(planned.stop), "actual": None, "why": done.stop_why}
    if done.original_stop is None:
        return shown | {"difference": None, "distance": None}
    meant = abs(planned.entry - planned.stop)
    held = abs(done.avg_entry - done.original_stop)
    change = held - meant
    shown |= {
        "actual": number(done.original_stop),
        "difference": number(done.original_stop - planned.stop, PLACES),
        "distance": {
            "planned": number(meant, PLACES),
            "actual": number(held, PLACES),
            "change": number(change, PLACES),
            "percent": number(change / meant, PLACES) if meant else None,
        },
    }
    if change > 0:
        shown["widerBy"] = number(change, PLACES)
    return shown


def compare(direction, planned, done):
    long = direction == "long"
    better = planned.entry - done.avg_entry if long else done.avg_entry - planned.entry
    return {
        "entry": {
            "planned": number(planned.entry),
            "actual": number(done.avg_entry, PLACES),
            "difference": number(better, PLACES),
            "percent": number(better / planned.entry, PLACES),
        },
        "stop": _stop(planned, done),
        "shares": {
            "planned": planned.shares,
            "actual": number(done.shares),
            "difference": None if planned.shares is None else number(done.shares - planned.shares),
        },
        "adds": [{"quantity": number(q), "avgEntry": number(p, PLACES)} for q, p in done.adds],
    }


def for_trade(version, facts_trade):
    """The comparison for a trade as the rules see it (their TradeFacts)."""
    # imported here: the journal's results build on nothing in plans
    from app.journal.results import evaluate

    trade = facts_trade.trade
    parts = evaluate(trade, facts_trade.stops).tranches
    first, adds = parts[0], parts[1:]
    price, why = facts_trade.original(trade.tranches[0])
    return compare(
        trade.direction,
        Planned(entry=version.entry, stop=version.stop, shares=version.shares),
        Done(
            avg_entry=first.avg_entry,
            shares=first.quantity,
            original_stop=price,
            stop_why=why,
            adds=[(a.quantity, a.avg_entry) for a in adds],
        ),
    )
