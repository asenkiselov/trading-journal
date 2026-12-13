"""SYNC-P0-005, 006, 008, 009: applying reports to the journal."""

from datetime import UTC, date, datetime
from decimal import Decimal as D

import pytest

from app.journal import views
from app.journal.models import (
    BorrowFeeRow,
    FillAdjustment,
    FillRecord,
    StopEvent,
    TradeRow,
    TrancheRow,
)
from app.sync.apply import apply
from app.sync.connector import SyncError
from app.sync.ibkr.report import parse
from app.sync.models import AccountValue, CashRow, PositionRow, RateRow, SyncChange
from tests.sync.fixtures import (
    borrow,
    cash,
    position,
    rate,
    report,
    statement,
    trade,
    value,
)


def day(**content):
    return report(statement(**content))


def later(**content):
    return report(statement(**content), generated="20240305;060000")


def full():
    return day(
        trades=[trade("e1", "BUY", 10, 5), trade("e2", "BUY", 1, 9, symbol="BBB", order="2")],
        cash=[cash("c1", "Dividends", "3")],
        borrow=[borrow("CCC", "-1")],
        positions=[position("AAA", "10")],
        values=[value("100")],
        rates=[rate()],
    )


def trades_seen(db, owner):
    db.expire_all()
    journal = views.Journal(db, owner.id)
    return [journal.detail(row) for row in journal.rows()]


def test_a_report_fills_the_journal(db, ann, ingest, rows):
    counts = ingest(full())
    assert counts["newFills"] == 2 and counts["cashItems"] == 1 and counts["borrowFees"] == 1
    assert {t["symbol"] for t in trades_seen(db, ann)} == {"AAA", "BBB"}
    for model, expected in ((CashRow, 1), (PositionRow, 1), (AccountValue, 1), (RateRow, 1)):
        assert len(rows(model)) == expected, model.__name__


def test_the_same_report_twice_changes_nothing(ingest, rows):
    ingest(full())
    models = (FillRecord, TradeRow, TrancheRow, CashRow, BorrowFeeRow, PositionRow, AccountValue)
    before = [sorted(str(r.id) for r in rows(m)) for m in models]
    counts = ingest(full())
    assert not any(counts.values())
    assert [sorted(str(r.id) for r in rows(m)) for m in models] == before
    assert rows(SyncChange) == []


def test_what_the_user_added_survives(db, ann, ingest, rows):
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))
    (row,) = rows(TradeRow)
    row.notes = "mine"
    db.add(
        StopEvent(
            owner_id=ann.id,
            tranche_id=rows(TrancheRow)[0].id,
            kind="original",
            price=D(4),
            effective_at=datetime.now(UTC),
            author="ann",
        )
    )
    fill = rows(FillRecord)[0]
    db.add(FillAdjustment(owner_id=ann.id, fill_id=fill.id, price=D(6), reason="typo"))
    db.commit()
    ingest(later(trades=[trade("e1", "BUY", 10, 5), trade("e2", "BUY", 5, 7, order="2")]))
    (seen,) = trades_seen(db, ann)
    assert seen["notes"] == "mine" and seen["quantity"] == "15"
    assert seen["tranches"][0]["originalStop"] == "4"
    assert seen["fills"][0]["price"] == "6"  # the correction still counts


def test_a_changed_value_is_applied_and_logged(ingest, rows):
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))
    counts = ingest(later(trades=[trade("e1", "BUY", 10, "5.25")]))
    assert counts["changedFills"] == 1
    assert rows(FillRecord)[0].price == D("5.25")
    (change,) = rows(SyncChange)
    assert change.kind == "changed" and change.old == {"price": "5"}
    assert change.new == {"price": "5.25"}


def test_an_older_report_never_overwrites_a_newer_one(ingest, rows):
    ingest(later(trades=[trade("e1", "BUY", 10, "5.25")]))
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))
    assert rows(FillRecord)[0].price == D("5.25")


def test_a_vanished_execution_is_cancelled_and_comes_back(db, ann, ingest, rows):
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))
    rows(TradeRow)[0].notes = "keep me"
    db.commit()
    assert ingest(later())["cancelledFills"] == 1
    assert rows(FillRecord)[0].cancelled_at is not None
    assert trades_seen(db, ann) == []  # nothing to show, but the notes are kept
    assert [r.notes for r in rows(TradeRow)] == ["keep me"]
    ingest(report(statement(trades=[trade("e1", "BUY", 10, 5)]), generated="20240306;060000"))
    (seen,) = trades_seen(db, ann)
    assert seen["notes"] == "keep me"
    assert [c.kind for c in rows(SyncChange)] == ["cancelled", "restored"]


def test_a_cancellation_row_cancels(ingest, rows):
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))
    ingest(
        later(
            trades=[
                trade("e1", "BUY", 10, 5),
                trade("e1", "BUY (Ca.)", 10, 5, kind="TradeCancel"),
            ]
        )
    )
    assert rows(FillRecord)[0].cancelled_at is not None


def test_an_older_report_applied_late_does_not_revive(ingest, rows):
    ingest(later())
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))
    assert rows(FillRecord)[0].cancelled_at is not None


def test_outside_its_period_a_report_cancels_nothing(ingest, rows):
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))
    ingest(report(statement(day="20240306")))
    assert rows(FillRecord)[0].cancelled_at is None


def test_many_vanished_executions_stop_the_sync(db, ingest, rows):
    ingest(day(trades=[trade(f"e{i}", "BUY", 1, 5, order=str(i)) for i in range(6)]))
    with pytest.raises(SyncError, match="6 executions"):
        ingest(later())
    db.rollback()
    assert not any(r.cancelled_at for r in rows(FillRecord))


def test_a_voided_fill_stays_voided(db, ingest, rows):
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))
    rows(FillRecord)[0].voided_at = datetime.now(UTC)
    db.commit()
    ingest(later(trades=[trade("e1", "BUY", 10, 5)]))
    assert rows(FillRecord)[0].voided_at is not None and len(rows(FillRecord)) == 1


def test_a_borrow_fee_is_one_record_per_day(ingest, rows):
    ingest(day(borrow=[borrow("CCC", "-1"), borrow("CCC", "-0.5")]))
    (fee,) = rows(BorrowFeeRow)
    assert (fee.symbol, fee.fee_date, fee.amount) == ("CCC", date(2024, 3, 4), D("1.5"))
    ingest(later(borrow=[borrow("CCC", "-2")]))
    assert [f.amount for f in rows(BorrowFeeRow)] == [D(2)]


def test_a_failure_leaves_everything_as_it_was(db, ingest, rows, monkeypatch):
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))

    def broken(*args):
        raise RuntimeError("stop")

    monkeypatch.setattr("app.sync.apply.rebuild", broken)
    with pytest.raises(RuntimeError):
        ingest(later(trades=[trade("e1", "BUY", 10, 6), trade("e9", "BUY", 1, 5)]))
    db.rollback()
    assert [(f.execution_ref, f.price) for f in rows(FillRecord)] == [("e1", D(5))]


def test_an_older_report_applied_again_does_not_revive(ingest, rows):
    older = day(trades=[trade("e1", "BUY", 10, 5)], positions=[position("AAA", "10")])
    ingest(later())
    ingest(older)
    ingest(older)
    assert rows(FillRecord)[0].cancelled_at is not None
    assert rows(PositionRow) == []


def add_stop(db, ann, rows, price=4):
    db.add(
        StopEvent(
            owner_id=ann.id,
            tranche_id=rows(TrancheRow)[0].id,
            kind="original",
            price=D(price),
            effective_at=datetime.now(UTC),
            author="ann",
        )
    )


@pytest.mark.parametrize(
    ("old", "new"),
    [("a.b.01.01", "a.b.01.02"), ("first", "second")],
    ids=["ibkr-revision", "same-order-and-time"],
)
def test_a_reissued_execution_keeps_what_the_user_added(db, ann, ingest, rows, old, new):
    ingest(day(trades=[trade(old, "BUY", 10, 5)]))
    rows(TradeRow)[0].notes = "mine"
    add_stop(db, ann, rows)
    db.commit()
    ingest(later(trades=[trade(new, "BUY", 10, "5.25")]))
    (seen,) = trades_seen(db, ann)
    assert (seen["notes"], seen["tranches"][0]["originalStop"]) == ("mine", "4")
    assert [f["price"] for f in seen["fills"]] == ["5.25"]
    assert len(rows(FillRecord)) == 1 and rows(SyncChange)[0].new["execution_ref"] == new


def test_a_different_execution_is_not_taken_for_a_reissue(db, ingest, rows):
    ingest(day(trades=[trade("e1", "BUY", 10, 5, order="1")]))
    ingest(later(trades=[trade("e2", "BUY", 10, 5, order="2")]))
    assert sorted((f.execution_ref, bool(f.cancelled_at)) for f in rows(FillRecord)) == [
        ("e1", True),
        ("e2", False),
    ]


def test_a_changed_ticker_keeps_the_trades(db, ann, ingest, rows):
    both = [
        trade("e1", "BUY", 1, 5, order="1"),
        trade("e2", "SELL", 1, 6, time="110000", order="2"),
        trade("e3", "BUY", 2, 7, time="120000", order="3"),
    ]
    ingest(day(trades=both))
    for number, row in enumerate(rows(TradeRow)):
        row.notes = f"note {number}"
    db.commit()
    kept = sorted(r.notes for r in rows(TradeRow))
    ingest(later(trades=[t.replace('symbol="AAA"', 'symbol="ZZZ"') for t in both]))
    seen = trades_seen(db, ann)
    assert sorted(t["notes"] for t in seen) == kept
    assert {t["symbol"] for t in seen} == {"ZZZ"}


def conversion(ref, quantity=1000, **more):
    return trade(ref, "BUY", quantity, "1.1", symbol="EUR.USD", category="CASH", **more)


def test_a_corrected_conversion_is_not_counted_twice(ingest, rows):
    ingest(day(trades=[conversion("f1")]))
    counts = ingest(later(trades=[conversion("f2", 900)]))
    assert counts["removedCash"] == 1
    assert [(c.reference, c.amount) for c in rows(CashRow)] == [("fx:f2", D(900))]
    ingest(day(trades=[conversion("f1")]))  # the old report again
    assert [c.reference for c in rows(CashRow)] == ["fx:f2"]


def test_a_cancelled_conversion_is_removed(ingest, rows):
    ingest(day(trades=[conversion("f1")]))
    cancel = trade(
        "f1", "BUY (Ca.)", 1000, "1.1", symbol="EUR.USD", category="CASH", kind="TradeCancel"
    )
    ingest(later(trades=[conversion("f1"), cancel]))
    assert rows(CashRow) == []


def test_a_cancellation_that_matches_nothing_is_reported(db, ann):
    report = parse(later(trades=[trade("zz", "BUY (Ca.)", 1, 5, kind="TradeCancel")]))
    apply(db, ann.id, "ibkr", report)
    assert "cancellation" in report.skipped[0].lower()


def test_a_new_ticker_on_part_of_a_trade_hides_no_stop(db, ann, ingest, rows):
    both = [trade("e1", "BUY", 1, 5, order="1"), trade("e2", "BUY", 1, 6, order="2")]
    ingest(day(trades=both))
    rows(TradeRow)[0].notes = "mine"
    db.commit()
    for tranche, price in zip(
        sorted(rows(TrancheRow), key=lambda t: t.position), (3, 4), strict=True
    ):
        db.add(
            StopEvent(
                owner_id=ann.id,
                tranche_id=tranche.id,
                kind="original",
                price=D(price),
                effective_at=datetime.now(UTC),
                author="ann",
            )
        )
    db.commit()
    ingest(later(trades=[both[0], both[1].replace('symbol="AAA"', 'symbol="ZZZ"')]))
    shown = {t["symbol"]: [x["originalStop"] for x in t["tranches"]] for t in trades_seen(db, ann)}
    assert shown == {"AAA": ["3"], "ZZZ": ["4"]}
    assert "mine" in [r.notes for r in rows(TradeRow)]


def test_a_cancelled_conversion_warns_once_at_most(db, ann, ingest):
    cancel = trade(
        "f1", "BUY (Ca.)", 1000, "1.1", symbol="EUR.USD", category="CASH", kind="TradeCancel"
    )
    ingest(day(trades=[conversion("f1")]))
    for generated in ("20240305;060000", "20240306;060000"):
        report_ = parse(report(statement(trades=[conversion("f1"), cancel]), generated=generated))
        apply(db, ann.id, "ibkr", report_)
        db.commit()
        assert report_.skipped == []


def test_an_unmatched_cancellation_reads_the_same_every_day(db, ann):
    seen = []
    for stamp in ("20240305", "20240306"):
        cancel = trade("zz", "BUY (Ca.)", 1, 5, day=stamp, kind="TradeCancel")
        report_ = parse(report(statement(day=stamp, trades=[cancel])))
        apply(db, ann.id, "ibkr", report_)
        db.commit()
        seen += report_.skipped
    assert len(seen) == 2 and len(set(seen)) == 1
