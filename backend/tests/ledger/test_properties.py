"""Spec 3 section 7, over many made-up accounts."""

from datetime import date
from decimal import Decimal as D

from hypothesis import given
from hypothesis import strategies as st

from app.ledger.balance import balance
from app.ledger.returns import returns

from .test_balance import book, fill, item
from .test_history import account, month

money = st.decimals(min_value=1, max_value=100000, places=2)
signed = st.decimals(min_value=-1000, max_value=1000, places=2)
price = st.decimals(min_value=1, max_value=500, places=2)


@given(
    first=money,
    later=money,
    out=money,
    others=st.lists(signed, max_size=5),
    bought=price,
    sold=price,
    borrowed=st.decimals(min_value=0, max_value=50, places=2),
)
def test_the_realized_balance_is_the_sum_of_its_parts(
    first, later, out, others, bought, sold, borrowed
):
    """Properties 1 and 2: each commission and borrow fee counts exactly once."""
    items = [item("deposit", first), item("deposit", later, day=5), item("withdrawal", -out, day=6)]
    items += [item("other", value) for value in others]
    items.append(item("borrow", -borrowed, day=5))  # IBKR charging what the fee already counts
    trades = [fill("buy", "10", bought, 4), fill("sell", "10", sold, 5, commission="2")]
    found = balance(book(items=items, fills=trades, borrow=[(5, borrowed)]), date(2024, 3, 8))
    trading = (sold - bought) * 10 - 3 - borrowed
    assert found.realized == first + later - out + sum(others, D(0)) + trading


# (what the account is worth before the day's cash flow, the flow): an account that can exist
worth = st.decimals(min_value=1000, max_value=100000, places=2)
days = st.lists(st.tuples(worth, st.sampled_from([D(0), D(500), D(-200)])), min_size=1, max_size=8)


@given(start=worth, later=days, extra=money)
def test_a_cash_flow_does_not_change_that_days_return_by_its_size(start, later, extra):
    """Property 3."""
    on = [date(2024, 3, 4 + n) for n in range(len(later) + 1)]
    values = [(on[0], start)] + [(on[n + 1], base + flow) for n, (base, flow) in enumerate(later)]
    flows = [(on[0], start)] + [(on[n + 1], flow) for n, (_, flow) in enumerate(later)]
    plain = returns(values, flows)[1]
    # the same day with `extra` more put in, and the value higher by exactly that
    bigger = [(d, v + extra if d == on[1] else v) for d, v in values]
    more = returns(bigger, flows + [(on[1], extra)])[1]
    assert abs(plain.total - more.total) < D("1e-15")


@given(values=st.lists(money, min_size=2, max_size=10))
def test_without_cash_flows_the_return_is_end_over_start(values):
    """Property 4."""
    on = [date(2024, 3, 4 + n) for n in range(len(values))]
    found = returns(list(zip(on, values, strict=True)), [(on[0], values[0])])
    assert abs(found[-1].total - (values[-1] / values[0] - 1)) < D("1e-15")


def test_the_same_report_again_gives_the_same_balances(api, synced):
    """Properties 5 and 6."""
    synced(*month(second="1040"))
    before = account(api)
    assert before["matches"] is False  # out by more than a dollar, so it warns
    synced(*month(second="1040"))
    assert account(api) == before
