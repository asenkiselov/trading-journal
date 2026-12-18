"""Turns fills into trades, tranches and first-in-first-out matches.

Pure: no database, no clock. The same fills in any order give the same result.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_DOWN, Decimal
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
SCORED_TYPES = {"STK", "ETF"}
_STEP = Decimal("0.00000001")


def trade_date(moment):
    """The US Eastern calendar date of an instant."""
    return moment.astimezone(EASTERN).date()


def share(total, quantity, of):
    """The part of `total` that belongs to `quantity` out of `of`, rounded towards zero."""
    return (total * quantity / of).quantize(_STEP, rounding=ROUND_DOWN)


@dataclass(frozen=True)
class Fill:
    id: uuid.UUID
    broker: str
    account: str
    symbol: str
    instrument_type: str
    side: str  # "buy" or "sell"
    quantity: Decimal
    price: Decimal
    commission: Decimal  # a cost is positive
    executed_at: datetime
    execution_ref: str
    order_ref: str | None = None
    voided: bool = False
    # the trader's merge or split (TRD-P1-001, D10da-1): the tranche to join in place of the order
    group_key: str | None = None

    def __post_init__(self):
        for name in ("quantity", "price", "commission"):
            if not isinstance(getattr(self, name), Decimal):
                raise TypeError(f"{name} must be a Decimal")
        if self.quantity <= 0 or self.price <= 0:
            raise ValueError("quantity and price must be above zero")
        if self.side not in ("buy", "sell"):
            raise ValueError("side must be buy or sell")


@dataclass
class Entry:
    fill_id: uuid.UUID
    quantity: Decimal
    price: Decimal
    commission: Decimal
    at: datetime


@dataclass
class Match:
    """Shares of one exit fill taken from one entry lot."""

    exit_fill_id: uuid.UUID
    quantity: Decimal
    entry_price: Decimal
    exit_price: Decimal
    exit_commission: Decimal
    at: datetime


@dataclass
class Tranche:
    key: str  # stays the same when trades are rebuilt
    entries: list[Entry] = field(default_factory=list)
    matches: list[Match] = field(default_factory=list)

    @property
    def quantity(self):
        return sum((e.quantity for e in self.entries), Decimal(0))

    @property
    def open_quantity(self):
        return self.quantity - sum((m.quantity for m in self.matches), Decimal(0))


@dataclass
class Trade:
    broker: str
    account: str
    symbol: str
    direction: str  # "long" or "short"
    opening_fill_id: uuid.UUID
    opening_part: int  # 1 when the trade opened with the second part of a split fill
    tranches: list[Tranche] = field(default_factory=list)
    fill_ids: list[uuid.UUID] = field(default_factory=list)

    @property
    def open_quantity(self):
        return sum((t.open_quantity for t in self.tranches), Decimal(0))

    @property
    def is_open(self):
        return self.open_quantity != 0

    @property
    def opened_at(self):
        return min(e.at for t in self.tranches for e in t.entries)

    @property
    def closed_at(self):
        if self.is_open:
            return None
        return max(m.at for t in self.tranches for m in t.matches)


def _order(fill):
    return (fill.executed_at, fill.execution_ref, str(fill.id))


class _Position:
    """The trades of one broker account and symbol, built fill by fill."""

    def __init__(self):
        self.trades = []
        self.open = None
        self.lots = []  # [tranche, shares left, price], oldest first
        self.keys_used = {}  # order or fill -> number of trades that used it
        self.tranches = {}  # order or fill -> tranche of the open trade

    def apply(self, fill):
        direction = "long" if fill.side == "buy" else "short"
        remaining, commission, part = fill.quantity, fill.commission, 0
        while remaining > 0:
            if self.open and self.open.direction != direction:
                quantity = min(remaining, self.open.open_quantity)
            else:
                quantity = remaining
            # the last part takes what is left, so the parts add up exactly
            cost = (
                commission
                if quantity == remaining
                else share(fill.commission, quantity, fill.quantity)
            )
            if self.open and self.open.direction != direction:
                self._exit(fill, quantity, cost)
            else:
                self._enter(fill, direction, quantity, cost, part)
            remaining, commission, part = remaining - quantity, commission - cost, part + 1

    def _enter(self, fill, direction, quantity, commission, part):
        if not self.open:
            self.open = Trade(fill.broker, fill.account, fill.symbol, direction, fill.id, part)
            self.trades.append(self.open)
            self.lots, self.tranches = [], {}
        base = fill.group_key or fill.order_ref or f"fill:{fill.id}"
        tranche = self.tranches.get(base)
        if not tranche:
            used = self.keys_used.get(base, 0)
            self.keys_used[base] = used + 1
            tranche = Tranche(f"{base}#{used + 1}" if used else base)
            self.tranches[base] = tranche
            self.open.tranches.append(tranche)
        tranche.entries.append(Entry(fill.id, quantity, fill.price, commission, fill.executed_at))
        self.lots.append([tranche, quantity, fill.price])
        self.open.fill_ids.append(fill.id)

    def _exit(self, fill, quantity, commission):
        remaining, left = quantity, commission
        while remaining > 0:
            tranche, available, entry_price = self.lots[0]
            taken = min(available, remaining)
            cost = left if taken == remaining else share(commission, taken, quantity)
            tranche.matches.append(
                Match(fill.id, taken, entry_price, fill.price, cost, fill.executed_at)
            )
            remaining, left = remaining - taken, left - cost
            if taken == available:
                self.lots.pop(0)
            else:
                self.lots[0][1] = available - taken
        self.open.fill_ids.append(fill.id)
        if not self.open.is_open:
            self.open = None


def group(fills):
    """Return (trades, fills that are not scored). Voided fills are ignored."""
    positions, not_scored = {}, []
    for fill in sorted((f for f in fills if not f.voided), key=_order):
        if fill.instrument_type not in SCORED_TYPES:
            not_scored.append(fill)
            continue
        key = (fill.broker, fill.account, fill.symbol)
        positions.setdefault(key, _Position()).apply(fill)
    trades = [t for key in sorted(positions) for t in positions[key].trades]
    return trades, not_scored
