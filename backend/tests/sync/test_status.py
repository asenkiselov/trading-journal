"""SYNC-P0-010 to 012: the position check and what the last sync did."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D

from sqlalchemy import select

from app.journal.models import (
    Attachment,
    ExitReason,
    FillRecord,
    MistakeTag,
    TradeMistakeTag,
    TradeRow,
)
from app.sync.models import SyncRun
from app.sync.status import status
from tests.sync.fixtures import borrow, position, report, statement, trade, value


def day(**content):
    content.setdefault("values", [value("100")])
    return report(statement(**content))


def manual(db, ann, side="buy", quantity=10, when=(2024, 3, 4, 15), account="U0000001"):
    record = FillRecord(
        owner_id=ann.id,
        broker="ibkr",
        account=account,
        symbol="AAA",
        instrument_type="STK",
        side=side,
        quantity=D(quantity),
        price=D(5),
        commission=D(0),
        executed_at=datetime(*when, tzinfo=UTC),
        execution_ref=f"manual:{when}:{quantity}",
        source="manual",
    )
    db.add(record)
    db.commit()
    return record


def check(db, ann, today=date(2024, 3, 5)):
    db.expire_all()
    return status(db, ann.id, today)


def test_matching_positions_give_no_warning(db, ann, ingest):
    ingest(
        day(
            trades=[trade("e1", "BUY", 10, 5), trade("e2", "SELL", 3, 6, symbol="BBB", order="2")],
            positions=[position("AAA", "10"), position("BBB", "-3")],
        )
    )
    assert check(db, ann)["warnings"]["positions"] == []


def test_each_difference_is_listed(db, ann, ingest):
    ingest(
        day(
            trades=[trade("e1", "BUY", 10, 5)],
            positions=[position("AAA", "8"), position("CCC", "-2")],
        )
    )
    assert [
        (d["symbol"], d["app"], d["broker"]) for d in check(db, ann)["warnings"]["positions"]
    ] == [
        ("AAA", "10", "8"),
        ("CCC", "0", "-2"),
    ]


def test_the_check_is_as_of_the_reports_day(db, ann, ingest):
    ingest(day(trades=[trade("e1", "BUY", 10, 5)], positions=[position("AAA", "10")]))
    manual(db, ann, when=(2024, 3, 6, 15))  # typed in for a later day
    assert check(db, ann)["warnings"]["positions"] == []


def test_a_manual_copy_of_a_synced_fill_is_pointed_out(db, ann, ingest):
    manual(db, ann)
    ingest(day(trades=[trade("e1", "BUY", 10, 5)], positions=[position("AAA", "10")]))
    warnings = check(db, ann)["warnings"]
    (duplicate,) = warnings["possibleDuplicates"]
    assert duplicate["symbol"] == "AAA"
    assert (duplicate["side"], duplicate["quantity"], duplicate["price"]) == ("buy", "10", "5")
    assert duplicate["executedAt"].startswith("2024-03-04")
    assert warnings["positions"][0]["app"] == "20"


def test_unassigned_fees_and_skipped_rows_are_listed(db, ann, ingest):
    ingest(day(borrow=[borrow("CCC", "-1.5")], trades=[trade("e1", "BUY", 1, 0)]))
    warnings = check(db, ann)["warnings"]
    assert [(f["symbol"], f["amount"]) for f in warnings["unassignedFees"]] == [("CCC", "1.50")]


def test_the_last_success_and_the_last_error(db, ann, connection):
    started = datetime(2024, 3, 4, 8, tzinfo=UTC)
    db.add_all(
        [
            SyncRun(
                owner_id=ann.id,
                connection_id=connection.id,
                started_at=started,
                finished_at=started,
                status="ok",
                period_from=date(2024, 3, 1),
                period_to=date(2024, 3, 4),
                counts={"newFills": 2},
                skipped=["AAA: something was not stored"],
            ),
            SyncRun(
                owner_id=ann.id,
                connection_id=connection.id,
                started_at=started + timedelta(hours=1),
                finished_at=started + timedelta(hours=1),
                status="failed",
                error="IBKR refused the request: 1012 Token has expired.",
                auth_failed=True,
            ),
        ]
    )
    db.commit()
    found = check(db, ann)
    assert found["lastSuccess"].startswith("2024-03-04") and found["periodTo"] == "2024-03-04"
    assert found["counts"] == {"newFills": 2} and "1012" in found["lastError"]
    # the failed one finished later, and it is the latest that finished
    assert found["lastFinished"].startswith("2024-03-04T09")
    assert found["warnings"]["token"] == {"rejected": True}
    assert found["warnings"]["skipped"] == ["AAA: something was not stored"]


def test_the_token_warning_starts_fourteen_days_ahead(db, ann, connection):
    connection.token_expires = date(2024, 3, 19)
    db.commit()
    assert check(db, ann, today=date(2024, 3, 4))["warnings"]["token"] is None
    assert check(db, ann, today=date(2024, 3, 5))["warnings"]["token"] == {"daysLeft": 14}


def test_skipped_rows_stay_listed_after_later_syncs(db, ann, connection):
    for hour, skipped in enumerate((["AAA 2024-03-04: not stored"], None)):
        moment = datetime(2024, 3, 4, hour, tzinfo=UTC)
        db.add(
            SyncRun(
                owner_id=ann.id,
                connection_id=connection.id,
                started_at=moment,
                finished_at=moment,
                status="ok",
                period_from=date(2024, 3, 1),
                period_to=date(2024, 3, 4),
                counts={},
                skipped=skipped,
            )
        )
    db.commit()
    assert check(db, ann)["warnings"]["skipped"] == ["AAA 2024-03-04: not stored"]


def test_a_hidden_trade_shows_what_it_holds(db, ann, ingest):
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))
    row = db.scalar(select(TradeRow))
    row.notes = "keep me"
    db.commit()
    ingest(report(statement(values=[value("100")]), generated="20240305;060000"))
    (hidden,) = check(db, ann)["warnings"]["hiddenTrades"]
    assert (hidden["symbol"], hidden["notes"], hidden["stops"]) == ("AAA", "keep me", [])


def test_a_fill_typed_as_one_and_reported_in_parts_is_pointed_out(db, ann, ingest):
    manual(db, ann, quantity=300)
    parts = [trade(f"e{n}", "BUY", 100, 5, order="9") for n in range(3)]
    ingest(day(trades=parts, positions=[position("AAA", "300")]))
    (duplicate,) = check(db, ann)["warnings"]["possibleDuplicates"]
    assert len(duplicate["syncedFillIds"]) == 3


def test_an_interrupted_run_is_not_the_latest_finished_one(db, ann, connection):
    started = datetime(2024, 3, 4, 8, tzinfo=UTC)
    common = {"owner_id": ann.id, "connection_id": connection.id}
    db.add_all(
        [
            SyncRun(
                **common,
                started_at=started,
                finished_at=started + timedelta(minutes=1),
                status="ok",
                period_from=date(2024, 3, 1),
                period_to=date(2024, 3, 4),
                counts={},
            ),
            SyncRun(**common, started_at=started + timedelta(hours=1), status="failed"),
        ]
    )
    db.commit()
    found = check(db, ann)
    assert found["lastFinished"].startswith("2024-03-04T08:01")
    assert found["lastStarted"].startswith("2024-03-04T08:00")


def test_a_hidden_trade_shows_its_review(db, ann, ingest):
    ingest(day(trades=[trade("e1", "BUY", 10, 5)]))
    row = db.scalar(select(TradeRow))
    row.lesson = "wait for the close"
    row.exit_reason_id = db.scalar(select(ExitReason).where(ExitReason.name == "sell rule")).id
    tag = db.scalar(select(MistakeTag).where(MistakeTag.name == "oversized"))
    db.add(TradeMistakeTag(owner_id=ann.id, trade_id=row.id, tag_id=tag.id))
    db.add(
        Attachment(
            owner_id=ann.id,
            trade_id=row.id,
            name="x.png",
            content_type="image/png",
            size=1,
            content_hash="0" * 64,
        )
    )
    db.commit()
    ingest(report(statement(values=[value("100")]), generated="20240305;060000"))
    (hidden,) = check(db, ann)["warnings"]["hiddenTrades"]
    assert hidden["lesson"] == "wait for the close"
    assert (hidden["exitReason"], hidden["mistakeTags"], hidden["screenshots"]) == (
        "sell rule",
        ["oversized"],
        1,
    )
