"""Task 3 (10a): how ready the app is to be the only record (D10a-4). Made-up data only."""

import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from app.agents.models import AgentKey
from app.backup.models import BackupRun
from app.journal.models import BorrowFeeRow
from app.journal.models import FillRecord as Fill
from app.journal.rebuild import rebuild
from app.models import now
from app.rules.models import BreakCheck
from app.sync.models import ConnectionRow, SyncRun
from tests.agents.conftest import agent, agent_client, live_settings, make_key  # noqa: F401

from .factories import row


def states(api):
    response = api.get("/api/import/check")
    assert response.status_code == 200, response.text
    return {c["key"]: c["state"] for c in response.json()["readiness"]}


def texts(api):
    return {c["key"]: c["text"] for c in api.get("/api/import/check").json()["readiness"]}


def round_trip(trade):
    trade()
    trade(side="sell", price="60", day=6)  # +98


def sync_run(db, owner_id, hours_ago, status="ok"):
    connection = db.query(ConnectionRow).filter_by(owner_id=owner_id).first()
    if not connection:
        connection = ConnectionRow(
            owner_id=owner_id, broker="ibkr", query_id="55", history_start=date(2024, 1, 1)
        )
        db.add(connection)
        db.flush()
    at = now() - timedelta(hours=hours_ago)
    db.add(SyncRun(
        owner_id=owner_id, connection_id=connection.id, started_at=at, finished_at=at,
        status=status, error=None if status == "ok" else "made-up failure",
        period_from=date(2024, 1, 1), period_to=date(2024, 3, 4), counts={},
    ))  # fmt: skip
    db.commit()


def test_nothing_set_up_yet(api):
    assert states(api) == {
        "accepted": "missing",
        "months": "missing",
        "backup": "missing",
        "restore": "missing",
        "sync": "missing",
        "syncWarnings": "missing",
        "rules": "missing",
        "agents": "missing",
    }
    assert all(texts(api).values())


def test_accepted_for_this_file_and_months_agreeing(api, trade, upload):
    round_trip(trade)
    upload([row(net=98)])
    assert states(api)["accepted"] == "missing" and states(api)["months"] == "ok"
    api.post("/api/import/accept", json={})
    assert states(api)["accepted"] == "ok"
    upload([row(net=97)])
    found = states(api)
    assert found["accepted"] == "attention" and found["months"] == "attention"
    assert "1 month" in texts(api)["months"]


def test_backups_by_age(api, db):
    db.add(BackupRun(started_at=now(), status="failed", error="made-up"))
    db.commit()
    assert states(api)["backup"] == "missing"
    old = now() - timedelta(days=3)
    db.add(BackupRun(started_at=old, finished_at=old, status="ok", size=5))
    db.commit()
    assert states(api)["backup"] == "attention"
    db.add(BackupRun(started_at=now(), finished_at=now(), status="ok", size=5))
    db.commit()
    assert states(api)["backup"] == "ok"
    assert states(api)["restore"] == "missing"  # no restore check is recorded by the app


def test_syncs_by_age_and_failure(api, db, ann):
    sync_run(db, ann.id, 72)
    assert states(api)["sync"] == "attention"
    sync_run(db, ann.id, 1)
    assert states(api)["sync"] == "ok" and states(api)["syncWarnings"] == "ok"
    sync_run(db, ann.id, 0, status="failed")
    assert states(api)["sync"] == "attention"
    assert "made-up failure" not in texts(api)["sync"]


def test_sync_warnings_are_counted(api, db, ann):
    sync_run(db, ann.id, 1)
    assert states(api)["syncWarnings"] == "ok"
    db.add(BorrowFeeRow(
        owner_id=ann.id, broker="test", account="A1", symbol="ZZZ", fee_date=date(2024, 3, 4),
        amount=Decimal("1.5"),
    ))  # fmt: skip  # a fee with no trade to go to
    db.commit()
    assert states(api)["syncWarnings"] == "attention"
    assert texts(api)["syncWarnings"] == "1 sync warning open; see the Sync screen."


def test_the_rule_check(api, db, ann, trade):
    round_trip(trade)
    assert states(api)["rules"] == "ok"
    check = db.get(BreakCheck, ann.id)
    check.failed_at, check.error = now(), "made-up"
    db.commit()
    assert states(api)["rules"] == "attention"


def test_agent_keys_by_use(api, live_settings):  # noqa: F811
    _, key = make_key(api, live_settings)
    assert states(api)["agents"] == "attention"
    assert agent_client(live_settings, key).get("/api/trades").status_code == 200
    assert states(api)["agents"] == "ok"


def test_another_owner_does_not_count(api, other_api, db, live_settings, ann):  # noqa: F811
    _, key = make_key(other_api, live_settings, name="bob")
    assert agent_client(live_settings, key).get("/api/trades").status_code == 200
    bob = db.query(AgentKey).one().owner_id
    assert bob != ann.id
    sync_run(db, bob, 1)
    found = states(api)
    assert (found["agents"], found["sync"], found["syncWarnings"]) == ("missing",) * 3


def test_agents_cannot_read_the_check(agent):  # noqa: F811
    assert agent.get("/api/import/check").status_code == 403


def test_signed_out(client):
    assert client.get("/api/import/check").status_code == 401


def test_fast_with_a_thousand_trades_and_rows(api, db, ann, upload):
    start = datetime(2020, 1, 2, 15, tzinfo=UTC)
    rows = []
    for i in range(1000):
        day = start + timedelta(days=i)
        symbol = f"S{i % 50}"
        for side, price, hours in (("buy", 10, 0), ("sell", 11, 1)):
            db.add(Fill(
                owner_id=ann.id, broker="test", account="A1", symbol=symbol,
                instrument_type="STK", side=side, quantity=Decimal(10), price=Decimal(price),
                commission=Decimal(0), executed_at=day + timedelta(hours=hours),
                execution_ref=f"p{i}-{side}", source="synced",
            ))  # fmt: skip
        rows.append(row(symbol, day=1, number=i + 1, net=10) | {
            "Entry Date": day.replace(tzinfo=None), "Final Date": day.replace(tzinfo=None),
        })  # fmt: skip
    db.flush()
    for n in range(50):
        rebuild(db, ann.id, "test", "A1", f"S{n}")
    db.commit()
    upload(rows)
    began = time.perf_counter()
    states(api)
    assert time.perf_counter() - began < 2
