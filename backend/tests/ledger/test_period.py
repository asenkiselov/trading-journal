"""Phase 10db Task 5: the return of a chosen period (CAP-P1-001; D10db-5). Made-up values."""

from datetime import date
from decimal import Decimal as D

from hypothesis import given
from hypothesis import strategies as st

from app.ledger.returns import between, returns


def on(day):
    return date(2024, 3, day)


def points(values, flows):
    return returns([(on(d), D(v)) for d, v in values], [(on(d), D(a)) for d, a in flows])


SIX = D("0.000001")


def test_a_period_without_flows_is_end_over_start():
    found = points([(4, "100"), (5, "110"), (6, "121"), (7, "133.1")], [(4, "100")])
    period = between(found, on(5), on(6))
    # from the value before the period (the 4th: 100) to its last day (the 6th: 121)
    assert period.total.quantize(SIX) == D("0.21")
    assert (period.first, period.last, period.approximate) == (on(5), on(6), False)


def test_a_deposit_inside_does_not_change_it():
    found = points([(4, "100"), (5, "110"), (6, "1110"), (7, "1221")], [(4, "100"), (6, "1000")])
    assert between(found, on(5), on(7)).total.quantize(SIX) == D("0.21")


def test_a_period_holding_the_first_day_starts_from_the_first_deposit():
    found = points([(4, "105"), (5, "115.5")], [(4, "100")])  # 100 put in, 105 by its evening
    period = between(found, on(1), on(5))
    assert period.total.quantize(SIX) == D("0.155") and period.first == on(4)


def test_money_there_before_the_first_day_starts_from_the_first_value():
    found = returns([(on(4), D(1000)), (on(5), D(1100))], [], started_with_money=True)
    assert between(found, on(1), on(5)).total.quantize(SIX) == D("0.1")


def test_no_value_in_the_period_gives_no_figure_and_says_why():
    found = points([(4, "100"), (5, "110")], [(4, "100")])
    period = between(found, on(10), on(20))
    assert period.total is None and period.why == "There is no account value in this period."


def test_figures_that_stopped_fitting_give_no_figure_only_for_their_period():
    found = points([(4, "100"), (5, "-5"), (6, "10"), (7, "12")], [(4, "100")])
    period = between(found, on(5), on(6))
    assert period.total is None and "do not fit together" in period.why
    # a period wholly after the day that did not fit is answered
    assert between(found, on(7), on(7)).total.quantize(SIX) == D("0.2")


def test_only_the_periods_own_days_make_it_approximate():
    # 100 put in on the 5th, a day without a value: the 6th cannot place it exactly
    found = points([(4, "100"), (6, "210"), (7, "231")], [(4, "100"), (5, "100")])
    assert between(found, on(6), on(6)).approximate is True
    later = between(found, on(7), on(7))
    assert later.approximate is False and later.total.quantize(SIX) == D("0.1")


@given(
    st.integers(min_value=100, max_value=1000),
    st.lists(st.integers(min_value=-20, max_value=30), min_size=6, max_size=14),
    st.lists(st.integers(min_value=-40, max_value=80), min_size=6, max_size=14),
    st.data(),
)
def test_periods_compound_to_the_whole(deposit, moves, flows_in, data):
    count = len(moves)
    days_ = [date(2024, 3, i + 1) for i in range(count)]
    # the first day starts from the deposit (within 1.5 times it), then gains, losses,
    # deposits and withdrawals, always leaving money in the account
    value, values, flows = D(deposit), [], [(days_[0], D(deposit))]
    for i, day in enumerate(days_):
        put = D(flows_in[i]) if i >= 2 and i < len(flows_in) else D(0)
        if put and value + put > 10:
            flows.append((day, put))
        else:
            put = D(0)
        value = max(value + D(moves[i]) + put, D(1))
        values.append((day, value))
    found = returns(values, flows)
    first, second = sorted(
        data.draw(st.lists(st.integers(2, count - 1), min_size=2, max_size=2, unique=True))
    )
    parts = [
        between(found, days_[0], days_[first - 1]),
        between(found, days_[first], days_[second - 1]),
        between(found, days_[second], days_[-1]),
    ]
    whole = between(found, days_[0], days_[-1])
    assert whole.total is not None
    joined = D(1)
    for part in parts:
        joined *= 1 + part.total
    assert abs(joined - 1 - whole.total) < D("1e-20")


ACCOUNT = {"broker": "ibkr", "account": "U0000001"}


def test_the_period_through_the_api(api, other_api, synced):
    from tests.ledger.test_history import month

    synced(*month(second="1063"))  # 1049 on the 4th, from 1000 put in; 1063 on the 5th
    asked = ACCOUNT | {"from": "2024-03-05", "to": "2024-03-31"}
    found = api.get("/api/account/returns", params=asked)
    assert found.status_code == 200, found.text
    assert found.json() == {
        "from": "2024-03-05",
        "to": "2024-03-31",
        "firstDay": "2024-03-05",
        "lastDay": "2024-03-05",
        "baseDay": "2024-03-04",
        "return": "0.013346",  # 1063 / 1049 - 1
        "approximate": False,
        "why": None,
    }
    empty = api.get(
        "/api/account/returns", params=ACCOUNT | {"from": "2024-04-01", "to": "2024-04-30"}
    )
    assert empty.json()["return"] is None and empty.json()["why"]
    backwards = ACCOUNT | {"from": "2024-03-31", "to": "2024-03-01"}
    assert api.get("/api/account/returns", params=backwards).status_code == 422
    assert other_api.get("/api/account/returns", params=asked).status_code == 404


def test_a_tiny_loss_is_not_shown_as_minus_zero():
    from app.ledger.api import _shown

    assert _shown(D("-0.0000004")) == "0" and _shown(D("-0.0000006")) == "-0.000001"


def test_money_added_by_hand_inside_makes_it_approximate(api, synced, add):
    from tests.ledger.test_history import month

    synced(*month(second="1063"))
    add(kind="deposit", amount="30", day="2024-03-05", note="made-up")
    asked = ACCOUNT | {"from": "2024-03-05", "to": "2024-03-31"}
    assert api.get("/api/account/returns", params=asked).json()["approximate"] is True
    earlier = ACCOUNT | {"from": "2024-03-01", "to": "2024-03-04"}
    assert api.get("/api/account/returns", params=earlier).json()["approximate"] is False
