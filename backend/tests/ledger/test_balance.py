"""CAP-P0-005 to 008 and 011: the balance and the value on a day. All figures are made up."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal as D

from app.journal.grouping import Fill, group
from app.ledger.balance import Book, balance
from app.ledger.items import Item


def at(day):
    return datetime(2024, 3, day, 15, tzinfo=UTC)


def on(day):
    return date(2024, 3, day)


def fill(side, quantity, price, day, symbol="AAA", commission="1", kind="STK"):
    return Fill(
        uuid.uuid4(), "ibkr", "A1", symbol, kind, side,
        D(quantity), D(price), D(commission), at(day), uuid.uuid4().hex,
    )  # fmt: skip


def item(kind, amount, day=4, currency="USD", **more):
    return Item("ibkr", "A1", kind, on(day), D(amount), currency, "ibkr", **more)


def book(items=(), fills=(), borrow=(), marks=None, rates=None):
    trades, unscored = group(list(fills))
    return Book(
        items=list(items),
        trades=trades,
        fills=list(fills),
        borrow=[(on(d), D(a)) for d, a in borrow],
        marks={(on(d), s): D(p) for (d, s), p in (marks or {}).items()},
        rates={c: {on(d): D(r) for d, r in days.items()} for c, days in (rates or {}).items()},
    )


def test_realized_balance_counts_every_part_once():
    books = book(
        items=[
            item("deposit", "5000"),
            item("deposit", "300", day=5),
            item("dividend", "12"),
            item("tax", "-2"),
            item("borrow", "-7"),  # the borrow fees below already count it
        ],
        fills=[fill("sell", "10", "50", 4), fill("buy", "10", "90", 6)],
        borrow=[(5, "7")],
    )
    found = balance(books, on(8))
    assert found.trading == D("-409")  # -400 price, -2 commissions, -7 borrow fee
    assert found.realized == D("4901")
    assert (found.borrow_fees, found.borrow_charged) == (D("7"), D("7"))


def test_fees_of_an_open_trade_count_and_later_things_do_not():
    books = book(
        items=[item("deposit", "5000"), item("deposit", "1", day=20)],
        fills=[fill("buy", "10", "50", 4), fill("sell", "10", "60", 9)],
        marks={(5, "AAA"): "55"},
    )
    found = balance(books, on(5))
    assert (found.realized, found.unrealized, found.value) == (D("4999"), D("50"), D("5049"))


def test_a_short_gains_when_the_price_falls():
    books = book(fills=[fill("sell", "10", "50", 4)], marks={(5, "AAA"): "45"})
    assert balance(books, on(5)).unrealized == D("50")


def test_part_closed_open_shares_use_the_entries_that_are_left():
    books = book(
        fills=[fill("buy", "10", "50", 4), fill("buy", "10", "60", 5), fill("sell", "15", "70", 6)],
        marks={(7, "AAA"): "65"},
    )
    found = balance(books, on(7))
    assert (found.unrealized, found.trading) == (D("25"), D("247"))  # 10x20 + 5x10 - 3


def test_a_missing_mark_leaves_the_value_unknown_and_names_it():
    found = balance(book(items=[item("deposit", "5000")], fills=[fill("buy", "1", "5", 4)]), on(5))
    assert (found.unrealized, found.value, found.no_mark) == (None, None, ["AAA"])


def test_accruals_are_added_when_the_report_has_them():
    books = book(items=[item("deposit", "100")])
    found = balance(books, on(4), D("3"), D("-1"))
    assert found.value == D("102")
    assert balance(books, on(4)).value == D("100")


def test_cash_in_another_currency_is_converted_and_revalued():
    deposit = item("deposit", "1000", currency="EUR", rate_to_usd=D("1.10"))
    rates = {"EUR": {4: "1.10", 6: "1.20"}}
    found = balance(book(items=[deposit], rates=rates), on(6))
    assert (found.realized, found.revaluation, found.value) == (D("1100"), D("100"), D("1200"))


def test_a_conversion_counts_its_fee_and_the_gap_to_the_days_rate():
    deposit = item("deposit", "1000", currency="EUR", rate_to_usd=D("1.10"))
    change = item(
        "fx", "-1000", day=5, currency="EUR",
        other_amount=D("1090"), other_currency="USD", fee=D("2"), fee_currency="USD",
    )  # fmt: skip
    rates = {"EUR": {4: "1.10", 5: "1.10", 6: "1.30"}}
    found = balance(book(items=[deposit, change], rates=rates), on(6))
    # 1090 dollars less the fee are held now; no euros are left to revalue
    assert found.value == D("1088")


def test_an_item_without_a_rate_is_held_out_and_listed():
    found = balance(book(items=[item("dividend", "5", currency="GBP")]), on(5))
    assert found.realized == D("0") and [i.currency for i in found.held_out] == ["GBP"]


def test_the_first_deposit_is_the_initial_capital():
    books = book(items=[item("deposit", "300", day=6), item("deposit", "5000", day=4)])
    assert balance(books, on(8)).initial == (on(4), D("5000"))
    assert balance(book(), on(8)).initial is None


def test_executions_that_are_not_scored_are_counted():
    books = book(fills=[fill("buy", "1", "5", 4, symbol="OPT", kind="OPT")])
    assert balance(books, on(5)).unscored == 1
