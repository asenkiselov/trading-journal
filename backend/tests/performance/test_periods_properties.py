"""Task 1: spec 6 §7.2: a period's net is the net of the trades closed in it. Made-up figures."""

from datetime import date, timedelta
from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from app.performance.periods import months, weeks
from tests.performance.helpers import made

TODAY = date(2024, 6, 30)
day = st.integers(0, 500).map(lambda n: TODAY - timedelta(days=n))
net = st.decimals(min_value=-5000, max_value=5000, places=4, allow_nan=False)
closed = st.lists(st.tuples(day, net.map(made)), max_size=40)


@settings(max_examples=150, deadline=None)
@given(closed)
def test_period_nets_add_up_and_each_trade_is_in_one_period(trades):
    total = sum((t.net_cents for _, t in trades), D(0))
    for rows in (weeks(trades, TODAY), months(trades, TODAY)):
        assert sum((D(r["net"]) for r in rows), D(0)) == total
        assert sum(r["trades"] for r in rows) == len(trades)
        names = [r.get("week") or r.get("month") for r in rows]
        assert names == sorted(names, reverse=True) and len(names) == len(set(names))


@settings(max_examples=150, deadline=None)
@given(closed)
def test_weeks_have_no_gaps(trades):
    rows = weeks(trades, TODAY)
    mondays = [date.fromisoformat(r["week"]) for r in rows]
    assert all(m.weekday() == 0 for m in mondays)
    assert all(a - b == timedelta(days=7) for a, b in zip(mondays, mondays[1:], strict=False))
