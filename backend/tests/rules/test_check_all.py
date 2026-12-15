"""Checking the whole journal at once: as the single checks say, and without scanning it again
for every trade (RUL-P0-018)."""

import sys
from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from app.rules.evaluate import check_all, checks
from app.rules.facts import STALE, Facts, event_day
from app.rules.limits import LimitHistory, Saved
from tests.rules.factories import START, facts, fill, stop, tier
from tests.rules.test_properties import given_limits, journals, limits

ZERO = Decimal(0)


class Scanning(Facts):
    """The look-ups as they were first written: every one goes through all trades."""

    def trades_of(self, account):
        return [t for t in self.trades if t.account == account]

    def open_in(self, account, moment):
        return [t for t in self.trades_of(account) if self.is_open(t, moment)]

    def opened_that_day(self, account, moment):
        day = event_day(moment)
        opened = [self.opened(t) for t in self.trades_of(account)]
        return sum(1 for o in opened if o <= moment and event_day(o) == day)

    def closes(self, account, moment, last):
        found = sorted(
            (closed, other.net_before(event_day(moment)))
            for other in self.trades_of(account)
            if (closed := self.closed(other)) and closed <= moment
        )
        return found[-last:]

    def closed_in(self, mine, names):
        return [
            t
            for t in self.trades_of(mine.account)
            if not t.trade.is_open and names & t.keys
        ]  # fmt: skip

    def account_value(self, account, day):
        days = self.values.get(account, {})
        near = [d for d in days if day - STALE <= d < day]
        return days[max(near)] if near else None

    def booked(self, account, start, moment, without=None):
        def counts(fill_id):
            at = self.moment(fill_id)
            return at <= moment and event_day(at) >= start

        total = ZERO
        for other in self.trades_of(account):
            if other is without:
                continue
            sign = 1 if other.trade.direction == "long" else -1
            for tranche in other.trade.tranches:
                for entry in tranche.entries:
                    if counts(entry.fill_id):
                        total -= entry.commission
                for match in tranche.matches:
                    if counts(match.exit_fill_id):
                        total += sign * (match.exit_price - match.entry_price) * match.quantity
                        total -= match.exit_commission
        today = event_day(moment)
        fees = self.borrow.get(account, [])
        return total - sum((a for d, a in fees if start <= d < today), ZERO)


def scanning(found):
    names = ("trades", "fills", "values", "borrow", "sectors", "limits", "bans", "renames")
    return Scanning(**{n: getattr(found, n) for n in names}, synced_at=found.synced_at)


fees = st.lists(
    st.tuples(
        st.sampled_from(["AAA", "BBB"]),
        st.integers(0, 12).map(lambda n: date(2024, 2, 28) + timedelta(days=n)),
        st.integers(1, 30).map(str),
    ),
    max_size=4,
)


@settings(max_examples=300, deadline=None)
@given(journals(), limits, fees, st.sets(st.integers(-40, 12)))
def test_all_at_once_is_the_same_as_scanning_for_each(journal, limit_set, charged, value_days):
    fills, stops = journal
    account = ("test", "A1")
    found = facts(
        # a second account, so that nothing leaks between them
        [f if f.symbol != "CCC" else f.__class__(**(vars(f) | {"account": "A2"})) for f in fills],
        stops,
        limits=given_limits(limit_set),
        sectors={"AAA": "x", "BBB": "x"},
        trade_fees=charged,
        borrow={account: [(day, Decimal(a)) for _, day, a in charged]},
        values={account: {date(2024, 3, 4) + timedelta(days=n): Decimal(900) for n in value_days}},
    )
    slow = scanning(found)
    assert check_all(found) == {t.id: checks(slow, t) for t in slow.trades}


def test_the_checks_use_every_look_up_that_is_compared(monkeypatch):
    names = [n for n, f in vars(Scanning).items() if callable(f) and n != "trades_of"]
    used = set()
    for name in names:
        scan = getattr(Scanning, name)
        assert hasattr(Facts, name)
        monkeypatch.setattr(
            Scanning, name, lambda *a, n=name, f=scan, **k: used.add(n) or f(*a, **k)
        )
    check_all(scanning(journal_of(3)))
    assert used == set(names)


def journal_of(count):
    fills, stops = [], {}
    for i in range(count):
        symbol, day = f"S{i % 40}", i / 4 - 400
        fills += [
            fill("buy", 10, 50, day, symbol=symbol, number=2 * i + 1, order=f"b{i}"),
            fill("sell", 10, 49, day + 0.9, symbol=symbol, number=2 * i + 2, order=f"s{i}"),
        ]
        stops[f"b{i}"] = [stop(48, at=day)]
    names = ("risk_per_trade", "total_open_risk", "position_size", "loss_per_day", "loss_per_month")
    limit_set = tier(**dict.fromkeys(names, "3.5"), open_positions="7", new_trades_per_day="7")
    history = LimitHistory([Saved(START - timedelta(days=900), limit_set)])
    return facts(fills, stops, limits=history)


def calls_for(count):
    """How many calls the checks make; unlike seconds, the same on every machine."""
    found, calls = journal_of(count), 0

    def listen(frame, event, arg):
        nonlocal calls
        calls += event in ("call", "c_call")

    sys.setprofile(listen)
    try:
        check_all(found)
    finally:
        sys.setprofile(None)
    return calls


def test_twice_the_trades_is_about_twice_the_work():
    assert calls_for(400) < 2.3 * calls_for(200)
