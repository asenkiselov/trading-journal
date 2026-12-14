"""Phase 6 task 1: what the account needs from a report (CAP-P0-001, 002, 005)."""

from decimal import Decimal as D

from sqlalchemy import select

from app.storage import LocalStorage
from app.sync.ibkr.report import parse
from app.sync.models import AccountValue, CashRow, RateRow, RawReport
from app.sync.reread import reread

from .fixtures import cash, rate, report, statement, trade, value

FX = dict(symbol="EUR.USD", category="CASH", sub="", commission="-2", commission_currency="EUR")


def one(**content):
    return report(statement(**content))


def test_accruals_are_read_and_absent_ones_stay_empty():
    (with_them,) = parse(
        one(values=[value("100", dividendAccruals="3", interestAccruals="-1.5")])
    ).values
    assert (with_them.dividend_accrual, with_them.interest_accrual) == (D("3"), D("-1.5"))
    (without,) = parse(one(values=[value("100")])).values
    assert (without.dividend_accrual, without.interest_accrual) == (None, None)


def test_the_fee_of_a_conversion_keeps_its_currency():
    (item,) = parse(one(trades=[trade("f1", "SELL", 1000, "1.1", **FX)])).cash
    assert (item.fee, item.fee_currency) == (D("2"), "EUR")


def test_a_charge_for_borrowing_stock_is_marked():
    items = [
        cash("c1", "Other Fees", "-4", description="AAA HARD TO BORROW FEE FOR MAR"),
        cash("c2", "Broker Interest Paid", "-5", description="AAA Borrow Fees"),
        cash("c3", "Broker Interest Paid", "-6", description="USD DEBIT INTEREST FOR MAR"),
        cash("c4", "Broker Interest Received", "7", description="Stock Yield loan interest"),
        cash("c5", "Something New", "1", description="made up"),
    ]
    kinds = [i.kind for i in parse(one(cash=items)).cash]
    assert kinds == ["borrow", "borrow", "interest", "interest", "other"]


def stored(db, live_settings, ann, ingest, raw):
    """A report applied before the app kept these fields."""
    ingest(raw)
    path, digest = LocalStorage(live_settings.data_dir).save("reports", raw, ".xml")
    record = db.scalars(select(RawReport)).one()
    record.path, record.sha256, record.reader_version = path, digest, 1
    for row in db.scalars(select(AccountValue)):
        row.dividend_accrual = row.interest_accrual = None
    for row in db.scalars(select(CashRow)):
        row.fee_currency, row.kind = None, "fee" if row.kind == "borrow" else row.kind
    db.commit()


def test_stored_reports_are_read_again_once(db, live_settings, ann, ingest, journal_rows):
    raw = one(
        trades=[trade("e1", "BUY", 10, 5), trade("f1", "SELL", 1000, "1.1", **FX)],
        cash=[cash("c1", "Other Fees", "-4", description="hard to borrow fee")],
        values=[value("100", dividendAccruals="3", interestAccruals="0")],
    )
    stored(db, live_settings, ann, ingest, raw)
    before = [[r.id for r in rows] for rows in journal_rows()]

    assert reread(db.get_bind(), live_settings) == []
    db.expire_all()
    assert db.scalars(select(AccountValue)).one().dividend_accrual == 3
    kinds = {r.reference: (r.kind, r.fee_currency) for r in db.scalars(select(CashRow))}
    assert kinds == {"c1": ("borrow", None), "fx:f1": ("fx", "EUR")}
    assert [[r.id for r in rows] for rows in journal_rows()] == before
    assert db.scalars(select(RawReport)).one().reader_version == 2


def test_a_stored_report_that_cannot_be_read_is_named(db, live_settings, ann, ingest):
    stored(db, live_settings, ann, ingest, one(values=[value("100")]))
    record = db.scalars(select(RawReport)).one()
    LocalStorage(live_settings.data_dir).delete(record.path)
    assert reread(db.get_bind(), live_settings) == [record.path]
    db.expire_all()
    assert reread(db.get_bind(), live_settings) == []  # not tried again and again


def test_rates_are_kept_for_both_sides_of_a_conversion_and_for_the_apps_currencies():
    yen = dict(symbol="USD.JPY", category="CASH", sub="", commission_currency="CHF")
    rates = [rate(source) for source in ("JPY", "CHF", "GBP", "ZAR")]
    found = parse(one(trades=[trade("f1", "BUY", 100, "150", **yen)], rates=rates)).rates
    assert sorted(r.currency for r in found) == ["CHF", "GBP", "JPY"]


def test_reading_again_adds_the_missing_rates(db, live_settings, ann, ingest):
    stored(db, live_settings, ann, ingest, one(values=[value("100")], rates=[rate("GBP")]))
    for row in db.scalars(select(RateRow)):
        db.delete(row)
    db.commit()
    assert reread(db.get_bind(), live_settings) == []
    assert [r.currency for r in db.scalars(select(RateRow))] == ["GBP"]


def test_a_passing_storage_fault_is_tried_again(db, live_settings, ann, ingest, monkeypatch):
    stored(db, live_settings, ann, ingest, one(values=[value("100")]))

    def fails(self, name):
        raise PermissionError("busy")

    monkeypatch.setattr(LocalStorage, "read", fails)
    reread(db.get_bind(), live_settings)
    db.expire_all()
    assert db.scalars(select(RawReport)).one().reader_version == 1


def test_reading_an_older_report_late_keeps_what_a_newer_one_said(db, live_settings, ann, ingest):
    old = one(values=[value("100", dividendAccruals="3", interestAccruals="0")])
    stored(db, live_settings, ann, ingest, old)
    newer = report(
        statement(values=[value("100", dividendAccruals="9", interestAccruals="0")]),
        generated="20240310;060000",
    )
    ingest(newer)
    assert reread(db.get_bind(), live_settings) == []
    db.expire_all()
    assert db.scalars(select(AccountValue)).one().dividend_accrual == 9
