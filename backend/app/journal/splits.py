"""A stock split turned into fill adjustments (SYNC-P1-003; D10db-4). Pure, Decimal only.

"N for M": every M old shares became N. The fills of trades still open at the start of the
split day, executed before it, get quantity x N/M and price x M/N; the commission is unchanged.
A trade is adjusted whole or not at all, so it never holds old and new prices at once: when one
of its fills cannot be adjusted, every one of its fills is refused, with the reason, for the
trader to correct by hand. A fill cannot be adjusted when it has an adjustment already, when it
also belongs to a trade that was closed by then (a fill that closed one position and opened the
other), or when its new quantity or price would not be exact to 8 places or within the limits.
"""

from dataclasses import dataclass
from datetime import datetime, time
from decimal import Decimal

from app.journal.grouping import EASTERN

PLACES = Decimal("0.00000001")  # what a stored number holds
LIMIT = Decimal("1000000000")  # as schemas.LIMIT


@dataclass(frozen=True)
class Change:
    fill_id: object
    quantity: tuple[Decimal, Decimal]  # (before, after)
    price: tuple[Decimal, Decimal]


def start_of(day):
    return datetime.combine(day, time(), EASTERN)


def reason(new, old, day):
    return f"Split {new} for {old} on {day.isoformat()}"


def open_at(trade, moment):
    """Was the trade open at that instant?"""
    closed = trade.closed_at
    return trade.opened_at < moment and (closed is None or closed >= moment)


def _exact(value):
    """The value if a stored number holds it exactly and it is within the limits, else None."""
    if value.quantize(PLACES) != value or not 0 < value <= LIMIT:
        return None
    return value


def _change(record, new, old):
    quantity = _exact(record.quantity * new / old)
    price = _exact(record.price * old / new)
    if quantity is None or price is None:
        return None
    return Change(record.id, (record.quantity, quantity), (record.price, price))


def affected(trades, records, adjusted, where, day, new, old):
    """Return (changes, refused [(fill id, why)]) in the order the fills were executed.

    `where` is (broker, account, symbol); `records` the stored fills by id, as received;
    `adjusted` the ids of fills that have an adjustment already.
    """
    start = start_of(day)
    new, old = Decimal(new), Decimal(old)
    elsewhere = {}  # fill id -> it is also in a trade that is not open at the start
    for trade in trades:
        if not open_at(trade, start):
            for fill_id in trade.fill_ids:
                elsewhere[fill_id] = True
    changes, refused = [], []
    for trade in trades:
        if (trade.broker, trade.account, trade.symbol) != where or not open_at(trade, start):
            continue
        before = [
            records[i]
            for i in dict.fromkeys(trade.fill_ids)  # a fill is listed once
            if records[i].executed_at < start and not records[i].voided_at
        ]
        mine, why = [], None
        # a correction may have moved a fill across the split day, or be in either units
        if any(i in adjusted for i in trade.fill_ids):
            why = "already corrected"
        for record in [] if why else before:
            change = _change(record, new, old)
            if record.id in elsewhere:
                why = "also part of a trade closed before the split"
            elif change is None:
                why = "not exact in new shares or prices (cash in lieu?)"
            mine.append((record, change))
            if why:
                break
        if why:
            # the whole trade waits for the trader: no fill of it is adjusted
            said = f"Its trade has an execution {why}, so it is left for you to correct by hand."
            refused += [(r, said) for r in before]
        else:
            changes += mine
    order = lambda pair: (pair[0].executed_at, pair[0].execution_ref)  # noqa: E731
    return (
        [c for _, c in sorted(changes, key=order)],
        [(r.id, why) for r, why in sorted(refused, key=order)],
    )
