"""Task 1: spec 6 §7.4: every breakdown's groups add up to the total. Made-up figures."""

from datetime import date, timedelta
from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from app.performance.breakdowns import Facts, breakdowns
from app.performance.stats import figures
from tests.performance.helpers import made

fact = st.builds(
    Facts,
    setup=st.sampled_from([None, ("s1", "Breakout"), ("s2", "Pullback")]),
    sector=st.sampled_from([None, "Tech", "Energy"]),
    direction=st.sampled_from(["long", "short"]),
    entry=st.integers(0, 60).map(lambda n: date(2024, 3, 4) + timedelta(days=n)),
)
net = st.decimals(min_value=-5000, max_value=5000, places=4, allow_nan=False)
trade = st.tuples(fact, st.builds(lambda n, h: made(n, hold=h), net, st.integers(0, 60)))


@settings(max_examples=150, deadline=None)
@given(st.lists(trade, max_size=40))
def test_groups_add_up_to_the_total(trades):
    total = figures([r for _, r in trades])
    for name, groups in breakdowns(trades).items():
        assert sum(g["trades"] for g in groups) == total["counts"]["closed"], name
        assert sum((D(g["net"]) for g in groups), D(0)) == D(total["net"]), name
        assert len({g["label"] for g in groups}) == len(groups), name
