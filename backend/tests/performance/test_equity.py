"""Task 3: equity curve and drawdown (PERF-P0-010; D-017, D9b-4). Made-up figures."""

from datetime import date, timedelta
from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from app.ledger.returns import returns
from app.performance.equity import equity


def days(*values):
    return [(date(2024, 3, 1) + timedelta(days=i), D(v)) for i, v in enumerate(values)]


def test_drawdown_falls_from_the_highest_point_and_recovers():
    curve = equity(returns(days(1000, 1100, 990, 1100, 1210), [(date(2024, 3, 1), D(1000))]))
    shown = [p["drawdown"] for p in curve["points"]]
    assert shown == ["0", "0", "-0.1", "0", "0"]
    assert curve["points"][1] == {
        "date": "2024-03-02", "value": "1100.00", "flow": "0.00", "return": "0.1",
        "drawdown": "0", "approximate": False,
    }  # fmt: skip
    assert curve["deepest"] == {"drawdown": "-0.1", "peak": "2024-03-02", "low": "2024-03-03"}
    assert curve["brokenOn"] is None


def test_a_deposit_moves_the_value_but_not_the_drawdown():
    flows = [(date(2024, 3, 1), D(1000)), (date(2024, 3, 3), D(5000))]
    curve = equity(returns(days(1000, 1000, 6000), flows))
    assert curve["points"][2]["value"] == "6000.00"
    assert [p["drawdown"] for p in curve["points"]] == ["0", "0", "0"]
    assert curve["deepest"] is None  # nothing was ever lost


def test_a_withdrawal_is_not_a_loss():
    flows = [(date(2024, 3, 1), D(1000)), (date(2024, 3, 2), D(-600))]
    curve = equity(returns(days(1000, 400), flows))
    assert curve["points"][1]["drawdown"] == "0" and curve["points"][1]["flow"] == "-600.00"


def test_no_points_and_a_broken_return():
    assert equity([]) == {"points": [], "deepest": None, "brokenOn": None}
    # a value that cannot follow from the one before breaks the return from that day
    curve = equity(returns(days(1000, 900, -50, 800), [(date(2024, 3, 1), D(1000))]))
    assert [p["date"] for p in curve["points"]] == ["2024-03-01", "2024-03-02"]
    assert curve["brokenOn"] == "2024-03-03"


value = st.decimals(min_value=1, max_value=100000, places=2, allow_nan=False)


@settings(max_examples=150, deadline=None)
@given(st.lists(value, min_size=1, max_size=40))
def test_drawdown_is_never_above_zero_and_the_deepest_is_the_lowest(values):
    curve = equity(returns(days(*values), [(date(2024, 3, 1), values[0])]))
    drops = [D(p["drawdown"]) for p in curve["points"]]
    assert all(d <= 0 for d in drops)
    if curve["deepest"]:
        assert D(curve["deepest"]["drawdown"]) == min(drops) < 0
        assert curve["deepest"]["peak"] < curve["deepest"]["low"]
    else:
        assert all(d == 0 for d in drops)


def test_a_drop_too_small_to_show_is_no_drawdown():
    curve = equity(returns(days("100000", "99999.99"), [(date(2024, 3, 1), D("100000"))]))
    assert curve["points"][1]["drawdown"] == "0" and curve["deepest"] is None
