"""What the checks are made from: trades, stops and settings as they were at a moment.

Pure: no database, no clock. A value that is missing is said to be missing, never guessed.
"""

import uuid
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from functools import cached_property
from itertools import accumulate
from typing import NamedTuple

from app.journal.grouping import Trade, trade_date
from app.journal.results import ZERO, effective_original
from app.rules.bans import ticker_key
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
    # what the result is about: "trade", "entry:<tranche row>" or "stop:<stop event>"
    cause: str = "trade"


@dataclass(frozen=True)
class StopFact:
    kind: str  # "original", "move" or "correction"
    price: Decimal
    effective_at: datetime
    entered_at: datetime
    confirmed: bool = True
    estimated: bool = False
    id: uuid.UUID | None = None
    history: uuid.UUID | None = None  # the entry it was made on, if merged into this one
    merged_into: uuid.UUID | None = None
    merged_at: datetime | None = None


class Rename(NamedTuple):
    """The broker gave a ticker a new name; both as ticker_key spells them."""

    old: str
    new: str
    after: Moment  # the last execution recorded under the old name


@dataclass(frozen=True)
class PlanFact:
    """The plan that covers a trade: the version saved last before the first fill."""

    verdict: str  # FAIL or CONDITIONAL_PASS
    identified_at: datetime  # for an agent's plan, when it was uploaded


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
    rows: dict = field(default_factory=dict)  # tranche key -> its row id
    plan: PlanFact | None = None

    @property
    def symbols(self):
        return (self.trade.symbol, *self.former)

    @property
    def keys(self):
        return {ticker_key(symbol) for symbol in self.symbols}

    def net_before(self, day):
        """The result as known at the start of `day`: later borrow fees were not charged yet."""
        return self.before_borrow - sum((a for d, a in self.borrow if d < day), ZERO)

    @property
    def account(self):
        return (self.trade.broker, self.trade.account)

    def cause(self, tranche):
        return f"entry:{self.rows.get(tranche.key, tranche.key)}"

    def original(self, tranche, entries=None, history=None):
        """(original stop price, None) or (None, why it is not known).

        `entries` are the parts of the order filled by the moment looked at; else all.
        `history`: the stop as it was on an entry that was merged into this one.
        """
        given = self.stops[tranche.key]
        stop = effective_original([s for s in given if s.history == history])
        return self.usable(stop or effective_original(given), tranche, entries)

    def usable(self, stop, tranche, entries=None):
        """(its price, None) or (None, why it cannot be used as the original stop)."""
        entries = entries or tranche.entries
        shares = sum((e.quantity for e in entries), ZERO)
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
    renames: list[Rename] = field(default_factory=list)
    synced_at: datetime | None = None  # when the last good sync started
    # trades opened from then on need a linked plan; None: none does (D8a-1)
    plans_since: datetime | None = None

    def __post_init__(self):
        # rows come from the database in any order; results must not depend on it
        self.trades = sorted(self.trades, key=self.opened)

    @cached_property
    def _moments(self):
        # in UTC, so that time between two moments is real time also when clocks change
        return {
            i: Moment(fill.executed_at.astimezone(UTC), fill.execution_ref, str(fill.id))
            for i, fill in self.fills.items()
        }

    def moment(self, fill_id):
        return self._moments[fill_id]

    def moments(self, tranche):
        """Of each fill that made the entry, in order."""
        return sorted({self.moment(e.fill_id) for e in tranche.entries})

    def day_ends(self, tranche):
        """The last fill of each US Eastern day: within a day an order has one price."""
        last = {event_day(m): m for m in self.moments(tranche)}
        return list(last.values())

    def opened(self, mine):
        return self.moment(mine.trade.opening_fill_id)

    def names(self, mine):
        """The ticker's own names, and those it had before, if the trade came after the change."""
        found, opened = set(mine.keys), self.opened(mine)
        while more := {r.old for r in self.renames if r.new in found and r.after < opened} - found:
            found |= more
        return found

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

    @cached_property
    def _accounts(self):
        found = {}
        for trade in self.trades:
            found.setdefault(trade.account, []).append(trade)
        return {
            account: _Account(self, trades, self.borrow.get(account, []))
            for account, trades in found.items()
        }

    def _in(self, account):
        return self._accounts.get(account) or _Account(self, [], self.borrow.get(account, []))

    def open_in(self, account, moment):
        """The trades open in the account at that moment."""
        return self._in(account).open_at(moment)

    def opened_that_day(self, account, moment):
        """How many trades the account had opened that US Eastern day by that moment."""
        of = self._in(account)
        return bisect_right(of.opened, moment) - bisect_left(of.opened_days, event_day(moment))

    def closes(self, account, moment, last):
        """The last few closes by that moment: (when, the result as known that day)."""
        of = self._in(account)
        end = bisect_right(of.closed, moment)
        return [
            (of.closed[i], of.closed_trades[i].net_before(event_day(moment)))
            for i in range(max(0, end - last), end)
        ]

    def closed_in(self, mine, names):
        """Closed trades of the same account in any of these tickers."""
        by_ticker = self._accounts[mine.account].by_ticker
        return [t for name in names for t in by_ticker.get(name, ())]

    def booked(self, account, start, moment, without=None):
        """Results and commissions of the account, from that day until that moment.

        Less its borrow fees; that of the day itself is charged after it ends.
        `without`: a trade whose own amounts are left out.
        """
        of, today = self._in(account), event_day(moment)
        own = sum(
            (
                amount
                for at, amount in (self.bookings(without) if without else ())
                if at <= moment and event_day(at) >= start
            ),
            ZERO,
        )
        return (
            of.booked.between(start, moment)
            - own
            - of.fees.between(start, today - timedelta(days=1))
        )

    def bookings(self, mine):
        """Each change of the account by one trade: (when, amount)."""
        sign = 1 if mine.trade.direction == "long" else -1
        for tranche in mine.trade.tranches:
            for entry in tranche.entries:
                yield self.moment(entry.fill_id), -entry.commission
            for match in tranche.matches:
                gained = sign * (match.exit_price - match.entry_price) * match.quantity
                yield self.moment(match.exit_fill_id), gained - match.exit_commission

    def account_value(self, account, day):
        """The broker's value of the latest day before `day`, or None."""
        days = self.values.get(account, {})
        near = (day - timedelta(days=n) for n in range(1, STALE.days + 1))
        return next((days[d] for d in near if d in days), None)


class _Sums:
    """Amounts in order of time, added up once, so that any stretch is one subtraction."""

    def __init__(self, dated):
        """`dated`: (day, position in time, amount)"""
        dated = sorted(dated, key=lambda item: item[1])
        self.days = [day for day, _, _ in dated]
        self.places = [place for _, place, _ in dated]
        self.totals = [ZERO, *accumulate(amount for _, _, amount in dated)]

    def between(self, first_day, last_place):
        start, end = bisect_left(self.days, first_day), bisect_right(self.places, last_place)
        return self.totals[end] - self.totals[start] if end > start else ZERO


class _Account:
    """One account's trades, put in order once. Every list here goes by time."""

    def __init__(self, facts, trades, borrow):
        self.opened = [facts.opened(t) for t in trades]
        self.opened_days = [event_day(o) for o in self.opened]
        done = sorted(
            ((facts.closed(t), t) for t in trades if not t.trade.is_open), key=lambda pair: pair[0]
        )
        self.closed, self.closed_trades = [c for c, _ in done], [t for _, t in done]
        self.by_ticker = {}
        for _, trade in done:
            for name in trade.keys:
                self.by_ticker.setdefault(name, []).append(trade)
        self.booked = _Sums(
            (event_day(at), at, amount) for t in trades for at, amount in facts.bookings(t)
        )
        self.fees = _Sums((day, day, amount) for day, amount in borrow)
        self._follow(trades, done)

    def _follow(self, trades, done):
        """The open trades after each opening and each close."""
        # one fill can close a trade and open the next: the close comes first
        events = [(at, 0, t) for at, t in done]
        events += [(at, 1, t) for at, t in zip(self.opened, trades, strict=True)]
        self.changed, self.open_after, now_open = [], [], []
        for at, opening, trade in sorted(events, key=lambda e: e[:2]):
            now_open = [*now_open, trade] if opening else [t for t in now_open if t is not trade]
            self.changed.append(at)
            self.open_after.append(now_open)

    def open_at(self, moment):
        index = bisect_right(self.changed, moment)
        return self.open_after[index - 1] if index else []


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
