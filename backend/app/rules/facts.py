"""What the checks are made from: trades, stops and settings as they were at a moment.

Pure: no database, no clock. A value that is missing is said to be missing, never guessed.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import NamedTuple

from app.journal.grouping import Trade, trade_date
from app.journal.results import ZERO, effective_original
from app.rules.limits import LimitHistory

OK, BREAK = "ok", "break"
CANNOT, NOT_CHECKED = "cannot_evaluate", "not_checked"
# an account value stands in over a weekend or holiday, not longer
STALE = timedelta(days=5)


class Moment(NamedTuple):
    """A place in the order of fills; several can share one second."""

    at: datetime
    ref: str
    id: str


def end_of(at):
    """Just after every fill of that instant."""
    return Moment(at, "\U0010ffff", "")


@dataclass(frozen=True)
class Check:
    rule: str
    status: str
    at: datetime
    limit: Decimal | int | None = None
    actual: Decimal | int | None = None
    missing: tuple[str, ...] = ()
    tranche: int | None = None  # which entry (0) or add, when the check is about one
    entered_late: bool = False  # the stop was typed in after the day of the entry
    retrospective: bool = False  # from before the first limits were saved


@dataclass(frozen=True)
class StopFact:
    kind: str  # "original", "move" or "correction"
    price: Decimal
    effective_at: datetime
    entered_at: datetime
    confirmed: bool = True
    estimated: bool = False


@dataclass
class TradeFacts:
    id: uuid.UUID
    trade: Trade
    before_borrow: Decimal  # the result after commissions, without borrow fees
    stops: dict[str, list[StopFact]]  # by tranche key, in the order they were entered
    disputed: frozenset[str] = frozenset()  # tranches whose stops disagree
    has_setup: bool = False
    no_plan: bool = False
    borrow: list[tuple[date, Decimal]] = field(default_factory=list)
    former: tuple[str, ...] = ()  # what the ticker was called before the broker renamed it

    @property
    def symbols(self):
        return (self.trade.symbol, *self.former)

    def net_before(self, day):
        """The result as known at the start of `day`: later borrow fees were not charged yet."""
        return self.before_borrow - sum((a for d, a in self.borrow if d < day), ZERO)

    @property
    def account(self):
        return (self.trade.broker, self.trade.account)

    def original(self, tranche, entries=None):
        """(original stop price, None) or (None, why it is not known).

        `entries` are the parts of the order filled by the moment looked at; else all.
        """
        entries = entries or tranche.entries
        shares = sum((e.quantity for e in entries), ZERO)
        stop = effective_original(self.stops[tranche.key])
        name = f"the stop of {self.trade.symbol}"
        if stop is None:
            return None, f"{name} is not set"
        if tranche.key in self.disputed:
            return None, f"{name} has two different values"
        if not stop.confirmed:
            return None, f"{name} is not confirmed"
        if stop.estimated:
            return None, f"{name} is only an estimate"
        if self.loss(shares, cost_of(entries), stop.price) <= 0:
            return None, f"{name} is on the wrong side of the entry price"
        return stop.price, None

    def moves(self, tranche):
        """Confirmed moves by the time they were made; ties in the order they were entered."""
        found = [s for s in self.stops[tranche.key] if s.kind == "move" and s.confirmed]
        return sorted(found, key=lambda s: s.effective_at)

    def stop_at(self, tranche, at, entries):
        """The stop in effect at that instant: the last move made by then, else the original."""
        made = [s for s in self.moves(tranche) if s.effective_at <= at]
        if made and tranche.key not in self.disputed:
            return made[-1].price, None
        return self.original(tranche, entries)

    def loss(self, shares, cost, stop):
        """What is lost if the shares go from what they cost to the stop; below zero is a gain."""
        lost = cost - stop * shares
        return lost if self.trade.direction == "long" else -lost


def cost_of(entries):
    return sum((e.quantity * e.price for e in entries), ZERO)


@dataclass
class Facts:
    trades: list[TradeFacts]
    fills: dict  # id -> the fill as it counts
    values: dict  # account -> {day: the broker's value in US dollars}
    borrow: dict  # account -> [(day, fee)]
    sectors: dict  # ticker key -> sector
    limits: LimitHistory
    bans: list = field(default_factory=list)
    synced_at: datetime | None = None  # when the last good sync started

    def __post_init__(self):
        # rows come from the database in any order; results must not depend on it
        self.trades = sorted(self.trades, key=self.opened)

    def moment(self, fill_id):
        fill = self.fills[fill_id]
        # in UTC, so that time between two moments is real time also when clocks change
        return Moment(fill.executed_at.astimezone(UTC), fill.execution_ref, str(fill.id))

    def moments(self, tranche):
        """Of each fill that made the entry, in order."""
        return sorted({self.moment(e.fill_id) for e in tranche.entries})

    def day_ends(self, tranche):
        """The last fill of each US Eastern day: within a day an order has one price."""
        last = {event_day(m): m for m in self.moments(tranche)}
        return list(last.values())

    def opened(self, mine):
        return self.moment(mine.trade.opening_fill_id)

    def closed(self, mine):
        """The moment of the last exit, or None while shares are held."""
        if mine.trade.is_open:
            return None
        return max(self.moment(m.exit_fill_id) for t in mine.trade.tranches for m in t.matches)

    def entered_by(self, tranche, moment):
        return [e for e in tranche.entries if self.moment(e.fill_id) <= moment]

    def held(self, tranche, moment):
        """(shares, what they cost) of the entry at that moment."""
        entries = self.entered_by(tranche, moment)
        gone = [m for m in tranche.matches if self.moment(m.exit_fill_id) <= moment]
        shares = sum((e.quantity for e in entries), ZERO) - sum((m.quantity for m in gone), ZERO)
        return shares, cost_of(entries) - sum((m.quantity * m.entry_price for m in gone), ZERO)

    def is_open(self, mine, moment):
        return any(self.held(t, moment)[0] for t in mine.trade.tranches)

    def same_account(self, mine):
        return [t for t in self.trades if t.account == mine.account]

    def open_trades(self, mine, moment):
        """The trades open in the same account at that moment, this one among them."""
        return [t for t in self.same_account(mine) if self.is_open(t, moment)]

    def account_value(self, mine, day):
        """The broker's value of the latest day before `day`, or None."""
        days = self.values.get(mine.account, {})
        near = [d for d in days if day - STALE <= d < day]
        return days[max(near)] if near else None


def judge_count(rule, moment, limit, count, at_most=None, missing=()):
    """`at_most` is what the count could be if everything unknown counted."""
    if limit is None:
        return Check(rule, NOT_CHECKED, moment.at)
    status = OK
    if count > limit:
        status = BREAK
    elif missing and (at_most is None or at_most > limit):
        status = CANNOT
    unknown = tuple(missing) if status == CANNOT else ()
    return Check(rule, status, moment.at, limit, count, unknown)


def judge_percent(rule, at, limit, part, whole, missing=(), reached=False, value_day=None):
    """Is `part` more than `limit` percent of `whole`? `reached`: equality counts too.

    `whole` is None when the account value before `value_day` is not known. `part`
    is the known part: more can only be added.
    """
    if limit is None:
        return Check(rule, NOT_CHECKED, at)
    if whole is None or whole <= 0:
        missing = (*missing, f"the account value before {value_day or trade_date(at)}")
        return Check(rule, CANNOT, at, limit, None, missing)
    # multiplied out, so that nothing is rounded before it is compared
    scaled, allowed = part * 100, limit * whole
    if scaled > allowed or (reached and part > 0 and scaled == allowed):
        status = BREAK
    else:
        status = CANNOT if missing else OK
    return Check(rule, status, at, limit, scaled / whole, tuple(missing))


def event_day(moment):
    return trade_date(moment.at)
