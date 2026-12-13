"""SYNC-P0-001, 002: the IBKR report becomes broker-neutral records."""

from datetime import UTC, date, datetime
from decimal import Decimal as D

import pytest

from app.sync.connector import ReportError
from app.sync.ibkr.report import parse
from tests.sync.fixtures import (
    ACCOUNT,
    borrow,
    cash,
    position,
    rate,
    report,
    statement,
    trade,
    value,
)


def one(**content):
    return parse(report(statement(**content)))


def test_only_executions_are_read():
    found = one(
        trades=[
            trade("e1", "BUY", 10, "5.5", order="77"),
            trade("e1", "BUY", 10, "5.5", level="ORDER"),
            trade("e1", "BUY", 10, "5.5", level="SYMBOL_SUMMARY"),
        ]
    )
    (fill,) = found.fills
    assert (fill.account, fill.symbol, fill.side, fill.instrument_type) == (
        ACCOUNT,
        "AAA",
        "buy",
        "STK",
    )
    assert (fill.quantity, fill.price, fill.commission) == (D(10), D("5.5"), D(1))
    assert (fill.execution_ref, fill.order_ref, fill.report_day) == ("e1", "77", date(2024, 3, 4))


def test_a_sale_has_a_positive_quantity():
    (fill,) = one(trades=[trade("e1", "SELL", 10, 5)]).fills
    assert (fill.side, fill.quantity) == ("sell", D(10))


@pytest.mark.parametrize(
    ("day", "expected_hour"), [("20240104", 15), ("20240704", 14)], ids=["winter", "summer"]
)
def test_times_are_us_eastern(day, expected_hour):
    (fill,) = parse(report(statement(day=day, trades=[trade("e1", "BUY", 1, 5, day=day)]))).fills
    assert fill.executed_at == datetime(2024, int(day[4:6]), 4, expected_hour, tzinfo=UTC)


def test_currency_conversions_are_cash_items_not_trades():
    found = one(
        trades=[
            trade("fx1", "SELL", 100, "1.1", symbol="EUR.USD", category="CASH", commission="-2")
        ]
    )
    assert found.fills == []
    (item,) = found.cash
    assert (item.kind, item.amount, item.currency) == ("fx", D(-100), "EUR")
    assert (item.other_amount, item.other_currency, item.fee) == (D("110.0"), "USD", D(2))


def test_other_instruments_are_kept_but_not_scored():
    found = one(
        trades=[
            trade("o1", "BUY", 1, 5, category="OPT", symbol="AAA   240315C00010000"),
            trade("f1", "BUY", 1, 5, currency="EUR"),
            trade("t1", "BUY", 1, 5, sub="ETF"),
        ]
    )
    assert [f.instrument_type for f in found.fills] == ["OPT", "FOREIGN", "ETF"]


def test_a_zero_price_execution_is_listed_as_skipped():
    found = one(trades=[trade("e1", "SELL", 1, 0)])
    assert found.fills == [] and "AAA" in found.skipped[0]


def test_a_cancellation_row_names_what_it_cancels():
    found = one(trades=[trade("e1", "BUY (Ca.)", 10, 5, kind="TradeCancel")])
    assert found.fills == [] and found.cancelled == [(ACCOUNT, "e1")]


def test_cash_items_have_a_neutral_kind():
    found = one(
        cash=[
            cash("1", "Deposits/Withdrawals", "500", currency="EUR", rate="1.1"),
            cash("2", "Deposits/Withdrawals", "-5"),
            cash("3", "Dividends", "3", day="20240304;202000", symbol="AAA"),
            cash("4", "Withholding Tax", "-1"),
            cash("5", "Broker Interest Paid", "-2"),
            cash("6", "Something New", "1"),
        ]
    )
    assert [c.kind for c in found.cash] == [
        "deposit",
        "withdrawal",
        "dividend",
        "tax",
        "interest",
        "other",
    ]
    assert found.cash[0].rate_to_usd == D("1.1") and found.cash[2].symbol == "AAA"


def test_fees_positions_values_and_rates():
    found = one(
        borrow=[borrow("BBB", "-0.5"), borrow("CCC", "0")],
        positions=[position("BBB", "-30"), position("AAA", "10")],
        values=[value("1234.5")],
        rates=[rate(), rate("JPY", "0.007")],
    )
    assert [(f.symbol, f.amount) for f in found.borrow] == [("BBB", D("0.5"))]
    assert [(p.symbol, p.quantity) for p in found.positions] == [("BBB", D(-30)), ("AAA", D(10))]
    assert found.values[0].total == D("1234.5")
    assert [r.currency for r in found.rates] == ["EUR"]


def test_the_period_and_time_of_the_report():
    found = parse(report(statement(day="20240304"), statement(day="20240306")))
    assert (found.period_from, found.period_to) == (date(2024, 3, 4), date(2024, 3, 6))
    assert found.accounts == [ACCOUNT]
    assert found.generated_at == datetime(2024, 3, 7, 4, 59, 59, tzinfo=UTC)


@pytest.mark.parametrize(
    ("missing", "name"),
    [("trades", "Trades"), ("positions", "Open Positions"), ("values", "Net Asset Value")],
)
def test_a_missing_section_is_named(missing, name):
    with pytest.raises(ReportError, match=name):
        parse(report(statement(without=(missing,))))


@pytest.mark.parametrize(
    "body",
    [
        b"not xml",
        b"<FlexQueryResponse><FlexStatements/></FlexQueryResponse>",
        b'<!DOCTYPE a [<!ENTITY b "c">]><FlexQueryResponse>&b;</FlexQueryResponse>',
        report(statement(trades=[trade("e1", "BUY", "many", 5)])),
    ],
    ids=["not-xml", "empty", "entity", "bad-number"],
)
def test_unusable_reports_are_refused(body):
    with pytest.raises(ReportError):
        parse(body)
