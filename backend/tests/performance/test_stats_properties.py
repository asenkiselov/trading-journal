"""Task 1: spec 6 §7.1, 7.5 and PERF-P0-008, for any set of trades. Figures are made up."""

import time
from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from app.performance.stats import figures
from tests.performance.helpers import made

# nets below a cent are kept: a trade can net 0.004 after fractional commissions
net = st.decimals(min_value=-5000, max_value=5000, places=4, allow_nan=False)
r = st.decimals(min_value=-5, max_value=5, places=2, allow_nan=False)


@st.composite
def trade(draw):
    """A closed or open trade; R only where the journal would score it."""
    is_open = draw(st.booleans())
    needs_review = draw(st.booleans())
    estimated = draw(st.booleans())
    scored = not (is_open or needs_review or estimated)
    return made(
        draw(net), r=draw(r) if scored else None, hold=draw(st.integers(0, 200)),
        is_open=is_open, needs_review=needs_review, estimated=estimated,
    )  # fmt: skip


@st.composite
def unscored(draw):
    """A closed trade with no R, whatever its result: it may only change the counts."""
    return made(draw(net), r=None, needs_review=draw(st.booleans()), estimated=True)


@settings(max_examples=200, deadline=None)
@given(st.lists(trade(), max_size=40))
def test_counts_add_up_and_net_is_the_sum_of_what_is_shown(trades):
    shown = figures(trades)
    counts = shown["counts"]
    assert counts["wins"] + counts["losses"] + counts["breakEven"] == counts["closed"]
    assert counts["closed"] + counts["open"] == len(trades)
    closed = [t for t in trades if t.result != "open"]
    assert D(shown["net"]) == sum((t.net_cents for t in closed), D(0))
    # a trade that shows 0.00 is break-even, never a win or a loss
    assert counts["breakEven"] == sum(1 for t in closed if t.net_cents == 0)
    if shown["averageWinner"] is not None:
        assert D(shown["averageWinner"]) > 0
    if shown["averageLoser"] is not None:
        assert D(shown["averageLoser"]) < 0


@settings(max_examples=200, deadline=None)
@given(st.lists(trade(), max_size=40), unscored())
def test_a_left_out_trade_changes_no_r_figure(trades, outsider):
    before = figures(trades)["r"]
    after = figures([*trades, outsider])["r"]
    for group in ("all", "winners", "losers"):
        assert after[group]["average"] == before[group]["average"]
        assert after[group]["counted"] == before[group]["counted"]
    assert after["all"]["of"] == before["all"]["of"] + 1
    left = after["leftOut"]
    assert left["needsReview"] + left["estimatedStop"] == sum(
        1 for t in [*trades, outsider] if t.result != "open" and t.r is None
    )


@settings(max_examples=200, deadline=None)
@given(st.lists(trade(), max_size=40), net.filter(lambda n: abs(n) >= D("0.01")), r)
def test_a_scored_trade_counts_once_in_its_group(trades, n, value):
    extra = made(n, r=value)
    before = figures(trades)["r"]
    after = figures([*trades, extra])["r"]
    group = "winners" if extra.result == "win" else "losers" if extra.result == "loss" else None
    assert after["all"]["counted"] == before["all"]["counted"] + 1
    if group:
        assert after[group]["counted"] == before[group]["counted"] + 1


def test_a_thousand_trades_are_counted_correctly_and_quickly():
    trades = [made(10 if i % 3 else -5, r=1 if i % 3 else -0.5, hold=i % 30) for i in range(1000)]
    start = time.perf_counter()
    shown = figures(trades)
    assert time.perf_counter() - start < 0.5
    assert shown["counts"]["closed"] == 1000
    assert shown["counts"]["wins"] == 666 and shown["counts"]["losses"] == 334
    assert shown["net"] == f"{666 * 10 - 334 * 5}.00"
    assert shown["r"]["all"]["counted"] == 1000
