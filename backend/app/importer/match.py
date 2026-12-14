"""Which entry or add of a trade each workbook row belongs to (SYNC-P0-014, 016). Pure."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Entry:
    ref: str  # stays the same when trades are rebuilt
    trade: str
    symbol: str
    direction: str
    day: date
    quantity: Decimal
    price: Decimal


@dataclass(frozen=True)
class Row:
    key: str
    ticker: str
    direction: str | None
    day: date | None
    shares: Decimal | None
    price: Decimal | None
    decision: str | None = None  # "link" or "skip"
    links: tuple = ()
    problem: str | None = None


@dataclass
class Found:
    status: str  # "matched", "skipped", "unmatched" or "unreadable"
    how: str | None = None  # "auto" or "linked"
    entries: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


def _same(row, entry):
    return (entry.symbol, entry.direction) == (row.ticker, row.direction)


def _by_price(rows, choices):
    """Each row takes the choice nearest in price, if no other row or choice is as near."""

    def nearest(item, others, price_of):
        gaps = sorted((abs(price_of(o) - item), i) for i, o in enumerate(others))
        if not gaps or (len(gaps) > 1 and gaps[0][0] == gaps[1][0]):
            return None
        return others[gaps[0][1]]

    taken = {}
    for row in rows:
        best = nearest(row.price, choices, lambda c: c[0])
        if best and nearest(best[0], rows, lambda r: r.price) is row:
            taken[row.key] = best[1]
    return taken


def _automatic(rows, free):
    """Exact ticker, direction, day and shares only; anything ambiguous is left alone.

    Rows that are one entry each are placed first. Only what is left is added up, so no
    entry can end up with two rows.
    """
    groups = {}
    for row in rows:
        groups.setdefault((row.ticker, row.direction, row.day, row.shares), []).append(row)
    taken, used = {}, set()
    for summed in (False, True):
        for key in sorted(groups):
            day, shares = key[2], key[3]
            wanted = [r for r in groups[key] if r.key not in taken]
            if not wanted:
                continue
            that_day = [
                e for e in free if _same(wanted[0], e) and e.day == day and e.ref not in used
            ]
            if not summed:
                choices = [(e.price, [e.ref]) for e in that_day if e.quantity == shares]
            else:
                if any(e.quantity == shares for e in free if _same(wanted[0], e) and e.day == day):
                    continue
                choices = _whole_days(that_day, shares)
            choices.sort()
            if len(wanted) == 1 and len(choices) == 1:
                found = {wanted[0].key: choices[0][1]}
            else:
                found = _by_price(wanted, choices)
            taken |= found
            used.update(ref for refs in found.values() for ref in refs)
    return taken


def _whole_days(entries, shares):
    """One order can fill as several entries of one trade on the same day."""
    trades = {}
    for entry in entries:
        trades.setdefault(entry.trade, []).append(entry)
    return [
        (sum(p.price * p.quantity for p in parts) / shares, sorted(p.ref for p in parts))
        for parts in trades.values()
        if len(parts) > 1 and sum(p.quantity for p in parts) == shares
    ]


def match(rows, entries):
    """{row key: Found}. The order of the input does not matter."""
    rows = sorted(rows, key=lambda r: r.key)
    entries = sorted(entries, key=lambda e: e.ref)
    known = {e.ref for e in entries}
    found, used, open_rows = {}, set(), []
    for row in rows:
        if row.problem:
            found[row.key] = Found("unreadable")
        elif row.decision == "skip":
            found[row.key] = Found("skipped")
        elif row.decision == "link" and row.links and set(row.links) <= known:
            found[row.key] = Found("matched", "linked", list(row.links))
            used |= set(row.links)
        else:
            open_rows.append(row)
    free = [e for e in entries if e.ref not in used]
    # a link whose entry has gone goes back to the user, never to another entry by itself
    taken = _automatic([r for r in open_rows if r.decision != "link"], free)
    for refs in taken.values():
        used |= set(refs)
    for row in open_rows:
        if row.key in taken:
            found[row.key] = Found("matched", "auto", taken[row.key])
            continue
        near = [
            e
            for e in entries
            if e.ref not in used
            and _same(row, e)
            and (
                e.day == row.day or (abs((e.day - row.day).days) == 1 and e.quantity == row.shares)
            )
        ]
        near.sort(key=lambda e: (abs((e.day - row.day).days), abs(e.price - row.price), e.ref))
        found[row.key] = Found("unmatched", suggestions=[e.ref for e in near[:5]])
    return found
