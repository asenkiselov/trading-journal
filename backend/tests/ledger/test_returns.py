"""CAP-P0-009: time-weighted return. Deposits are not performance."""

from datetime import date
from decimal import Decimal as D

from app.ledger.returns import returns


def on(day):
    return date(2024, 3, day)


def run(values, flows):
    found = returns([(on(d), D(v)) for d, v in values], [(on(d), D(a)) for d, a in flows])
    return [p.total for p in found], found


def test_a_deposit_without_a_price_change_leaves_the_return_alone():
    totals, _ = run(
        [(4, "1000"), (5, "1100"), (6, "1600"), (7, "600")], [(4, "1000"), (6, "500"), (7, "-1000")]
    )
    assert totals == [D("0"), D("0.1"), D("0.1"), D("0.1")]


def test_without_cash_flows_it_is_end_over_start():
    totals, _ = run([(4, "100"), (5, "90"), (6, "120")], [(4, "100")])
    assert totals[-1].quantize(D("0.000001")) == D("0.2")


def test_the_first_day_starts_from_the_first_deposit():
    totals, _ = run([(4, "990")], [(4, "1000")])
    assert totals == [D("-0.01")]


def test_a_cash_flow_inside_a_gap_marks_the_return_approximate():
    _, inside = run([(4, "100"), (8, "150")], [(4, "100"), (6, "50")])
    _, at_end = run([(4, "100"), (8, "150")], [(4, "100"), (8, "50")])
    assert (inside[-1].approximate, at_end[-1].approximate) == (True, False)


def test_days_before_any_money_are_left_out():
    totals, found = run([(3, "0"), (4, "100")], [(4, "100")])
    assert [p.day for p in found] == [on(4)]


def test_figures_that_cannot_fit_give_no_return_rather_than_a_wrong_one():
    _, found = run([(4, "1000"), (5, "1000"), (6, "1100")], [(4, "1000"), (5, "5000")])
    assert [p.total for p in found] == [D("0"), None, None]


def test_an_emptied_account_can_be_filled_again():
    totals, _ = run([(4, "100"), (5, "0"), (6, "50")], [(4, "100"), (5, "-100"), (6, "50")])
    assert totals == [D("0"), D("0"), D("0")]
