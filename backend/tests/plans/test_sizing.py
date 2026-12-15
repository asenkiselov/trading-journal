"""PLAN-P0-004: shares from entry and stop. All figures are made up."""

from decimal import Decimal as D

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.plans.sizing import WrongSide, size


def test_the_example_of_the_spec_with_made_up_figures():
    found = size(D("7340.60"), D("0.5"), None, D("100"), D("95"), "long")
    # 7340.60 x 0.5% = 36.703; / 5 = 7.34 -> 7
    assert found.shares == 7
    assert found.risk == D("35")
    assert found.position == D("700")
    assert found.target_2r == D("110")
    assert found.target_3r == D("115")
    assert found.reason is None


def test_short_levels():
    found = size(D("10000"), D("1"), None, D("50"), D("52"), "short")
    assert found.shares == 50
    assert found.risk == D("100")
    assert found.target_2r == D("46")
    assert found.target_3r == D("44")


def test_the_position_limit_can_be_the_smaller():
    found = size(D("10000"), D("1"), D("10"), D("100"), D("99"), "long")
    assert found.shares == 10  # risk allows 100, position 10


def test_only_the_position_limit():
    assert size(D("10000"), None, D("10"), D("100"), D("99"), "long").shares == 10


@pytest.mark.parametrize(
    ("entry", "stop", "direction"),
    [
        ("100", "100", "long"),
        ("100", "101", "long"),
        ("100", "99", "short"),
        ("100", "100", "short"),
    ],
)
def test_stop_on_the_wrong_side(entry, stop, direction):
    with pytest.raises(WrongSide):
        size(D("10000"), D("1"), None, D(entry), D(stop), direction)


def test_zero_shares():
    found = size(D("1000"), D("0.1"), None, D("100"), D("50"), "long")
    assert found.shares == 0
    assert found.risk == D("0")
    assert found.reason == "the stop is too wide for the risk budget"


def test_no_account_value():
    found = size(None, D("1"), None, D("100"), D("95"), "long")
    assert found.shares is None and found.risk is None
    assert found.reason == "cannot evaluate: no account value"
    assert found.target_2r == D("110")


def test_no_limits():
    found = size(D("1000"), None, None, D("100"), D("95"), "long")
    assert found.shares is None
    assert found.reason == "no limits"


money = st.decimals(min_value=D("100"), max_value=D("10000000"), places=2)
price = st.decimals(min_value=D("0.01"), max_value=D("5000"), places=2)
pct = st.decimals(min_value=D("0.01"), max_value=D("100"), places=2)


@given(
    money,
    st.one_of(st.none(), pct),
    st.one_of(st.none(), pct),
    price,
    price,
    st.sampled_from(["long", "short"]),
)
def test_size_stays_within_the_limits(value, risk_pct, position_pct, entry, stop, direction):
    """Property 2: planned risk and position value are within the limits."""
    if entry == stop or (direction == "long") != (stop < entry):
        return
    found = size(value, risk_pct, position_pct, entry, stop, direction)
    if not found.shares:
        return
    if risk_pct is not None:
        assert found.risk * 100 <= value * risk_pct
    if position_pct is not None:
        assert found.shares * entry * 100 <= value * position_pct
    # one more share would break one of them
    more = found.shares + 1
    over_risk = risk_pct is not None and more * abs(entry - stop) * 100 > value * risk_pct
    over_size = position_pct is not None and more * entry * 100 > value * position_pct
    assert over_risk or over_size


def test_the_limit_that_gives_no_shares_is_named():
    found = size(D("1000"), None, D("1"), D("100"), D("95"), "long")
    assert found.shares == 0
    assert found.reason == "the entry price is too high for the position size limit"


def test_a_size_too_large_to_be_real():
    found = size(D("1000000"), None, None, D("0.0002"), D("0.0001"), "long")
    assert found.reason == "no limits"
    found = size(D("1000000"), D("100"), None, D("0.00000002"), D("0.00000001"), "long")
    assert found.shares is None
    assert found.reason == "the size is too large; check the prices"


def test_exact_with_many_digits():
    # 28-digit arithmetic would round this product up to a whole share
    value = D("99999999999.99999999")
    found = size(value, D("0.00000001"), None, D("1.00000001"), D("0.00000001"), "long")
    assert found.shares == 9
