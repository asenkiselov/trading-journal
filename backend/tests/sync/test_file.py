"""Phase 10db Task 1: a downloaded Flex file loads as the service would (SYNC-P1-001; D10db-1, 2).

Made-up reports only.
"""

from datetime import UTC, date, datetime

from sqlalchemy import func, select

from app.journal.models import FillRecord
from app.models import now
from app.sync import run
from app.sync.models import AccountValue, CashRow, ConnectionRow, RawReport, SyncRun
from app.users import create_user
from tests.sync.conftest import PASSWORD, ScriptedConnector
from tests.sync.fixtures import cash, report, statement, trade, value

GOOD = report(
    statement(
        trades=[trade("e1", "BUY", 10, 5), trade("e2", "BUY", 4, 6)],
        cash=[cash("c1", "Deposits/Withdrawals", "1000")],
        values=[value("1050")],
    )
)
CONNECTION = {"queryId": "55", "historyStart": "2024-03-01"}


def load(api, raw):
    return api.post("/api/sync/file", content=raw, headers={"content-type": "application/xml"})


def connected(api):
    assert api.put("/api/connections/ibkr", json=CONNECTION).status_code == 200


def fills_of(db, owner_id):
    db.expire_all()
    found = db.scalars(select(FillRecord).where(FillRecord.owner_id == owner_id))
    return sorted(
        (f.execution_ref, f.symbol, f.side, f.quantity, f.price, f.commission, f.executed_at)
        for f in found
    )


def shown(rows, fields):
    return sorted(tuple(getattr(r, f) for f in fields) for r in rows)


def test_a_file_loads_as_the_service_would(api, db, ann, engine, live_settings):
    connected(api)
    answer = load(api, GOOD)
    assert answer.status_code == 201, answer.text
    assert answer.json()["counts"]["newFills"] == 2 and answer.json()["counts"]["cashItems"] == 1

    # the same report through the sync's own path, for someone else
    bob = create_user(db, "bob", PASSWORD)
    row = ConnectionRow(
        owner_id=bob.id, broker="ibkr", query_id="55", history_start=date(2024, 3, 1)
    )
    db.add(row)
    db.commit()
    done = run.run_sync(
        engine, live_settings, row.id, ScriptedConnector(GOOD), today=date(2024, 3, 5),
        pause=lambda s: None,
    )  # fmt: skip
    assert done == "ok"
    assert fills_of(db, ann.id) == fills_of(db, bob.id)
    for model, fields in [
        (CashRow, ("reference", "kind", "amount", "currency", "day")),
        (AccountValue, ("day", "total", "cash", "stock", "currency")),
    ]:
        mine = [r for r in db.scalars(select(model)) if r.owner_id == ann.id]
        theirs = [r for r in db.scalars(select(model)) if r.owner_id == bob.id]
        assert mine and shown(mine, fields) == shown(theirs, fields), model.__name__
    runs = {r.owner_id: r for r in db.scalars(select(SyncRun))}
    assert runs[ann.id].counts == runs[bob.id].counts
    assert (runs[ann.id].source, runs[bob.id].source) == ("file", "service")
    assert runs[ann.id].status == "ok"
    (kept,) = db.scalars(select(RawReport).where(RawReport.owner_id == ann.id))
    assert (live_settings.data_dir / kept.path).read_bytes() == GOOD
    # the status screen counts a file as the last sync
    assert api.get("/api/sync/status").json()["lastSuccess"] is not None


def test_the_same_file_twice_changes_nothing(api, db, ann):
    connected(api)
    load(api, GOOD)
    before = fills_of(db, ann.id)
    again = load(api, GOOD)
    assert again.status_code == 201
    assert set(again.json()["counts"].values()) == {0}
    assert fills_of(db, ann.id) == before


def test_refused_files_change_nothing(api, db, ann, live_settings, engine):
    connected(api)
    other_account = GOOD.replace(b"U0000001", b"U0000009")
    with_entity = (
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "made-up">]>'
        b"<FlexQueryResponse>&e;</FlexQueryResponse>"
    )
    for raw, code in [
        (b"", 422),
        (b"not a report", 422),
        (b"<FlexQueryResponse/>", 422),
        (with_entity, 422),
        (b"<" + b"x" * (20 * 1024 * 1024 + 1), 413),
    ]:
        answer = load(api, raw)
        assert answer.status_code == code, raw[:40]
        assert "made-up" not in answer.text  # nothing of the file is repeated
    assert fills_of(db, ann.id) == []
    # an unreadable file is still kept, to be looked at
    kept = list((live_settings.data_dir / "reports").iterdir())
    assert any(f.read_bytes() == b"not a report" for f in kept)

    # a line for an account the statements do not name
    mixed = report(statement(trades=[trade("e7", "BUY", 1, 5, account="U0000009")]))
    answer = load(api, mixed)
    assert answer.status_code == 422 and "U0000009" not in answer.text
    # an error the reader does not expect: its kind only, and nothing changed
    odd = report(statement(trades=[trade("e8", "BUY", 1, 5, symbol="A.B.C", category="CASH")]))
    answer = load(api, odd)
    assert answer.status_code == 422
    assert answer.json()["detail"] == (
        "The file could not be loaded (ValueError). Nothing was changed."
    )
    assert fills_of(db, ann.id) == []

    # once the app holds an account, a file of another account is refused
    assert load(api, GOOD).status_code == 201
    held = fills_of(db, ann.id)
    answer = load(api, other_account)
    assert answer.status_code == 422
    assert answer.json()["detail"] == "The file is for an account the app holds no reports for."
    assert "U0000009" not in str(db.scalars(select(SyncRun.error)).all())
    assert fills_of(db, ann.id) == held

    # not while a sync runs: it holds its lock on the connection
    row = db.scalar(select(ConnectionRow).where(ConnectionRow.owner_id == ann.id))
    key = func.hashtextextended(f"sync:{row.id}", 0)
    with engine.connect() as syncing:
        assert syncing.execute(select(func.pg_try_advisory_lock(key))).scalar()
        assert load(api, GOOD).status_code == 409
        syncing.execute(select(func.pg_advisory_unlock(key)))
    # a run a crash left "running" does not block a file
    db.add(SyncRun(owner_id=ann.id, connection_id=row.id, status="running", started_at=now()))
    db.commit()
    assert load(api, GOOD).status_code == 201


def test_a_refused_file_is_recorded_as_a_failed_run(api, db, ann):
    connected(api)
    load(api, b"<FlexQueryResponse/>")
    (failed,) = db.scalars(select(SyncRun))
    assert (failed.status, failed.source) == ("failed", "file")
    assert failed.error == "The report holds no statements."


def test_needs_a_connection_and_is_the_owners_own(api, other_api, db, ann):
    assert load(api, GOOD).status_code == 404
    connected(api)
    # bob has no connection: ann's is never used for him
    assert load(other_api, GOOD).status_code == 404
    connected(other_api)
    assert load(other_api, GOOD).status_code == 201
    (bobs,) = [r for r in db.scalars(select(SyncRun))]
    mine = db.scalar(select(ConnectionRow).where(ConnectionRow.id == bobs.connection_id))
    assert bobs.owner_id == mine.owner_id != ann.id
    assert fills_of(db, ann.id) == []


def test_a_file_does_not_move_where_the_service_goes_on(api, db, ann, engine, live_settings):
    """A file of any period is loaded; the next service sync still starts from its own runs."""
    connected(api)
    later = report(statement(day="20240314", trades=[trade("e9", "BUY", 1, 5, day="20240314")]))
    assert load(api, later).status_code == 201
    row = db.scalar(select(ConnectionRow).where(ConnectionRow.owner_id == ann.id))
    connector = ScriptedConnector(GOOD)
    run.run_sync(
        engine, live_settings, row.id, connector, today=date(2024, 3, 20), pause=lambda s: None
    )
    # no service run yet: from the history start, not 2024-03-09 (five days before the file's end)
    assert connector.periods == [(date(2024, 3, 1), date(2024, 3, 20))]


def test_0017_down_and_up(engine, alembic_config):
    from alembic import command
    from sqlalchemy import inspect

    command.downgrade(alembic_config, "0016")
    assert "source" not in {c["name"] for c in inspect(engine).get_columns("sync_runs")}
    command.upgrade(alembic_config, "head")
    assert "source" in {c["name"] for c in inspect(engine).get_columns("sync_runs")}


def test_a_file_run_is_not_one_of_the_services_syncs(api, db, ann):
    """The worker's schedule goes by the service's runs only; the rules count a file to its end."""
    from app.rules.evaluate import load as facts_of
    from app.sync.worker import due

    connected(api)
    assert load(api, GOOD).status_code == 201
    row = db.scalar(select(ConnectionRow).where(ConnectionRow.owner_id == ann.id))
    service_runs = db.scalars(
        select(SyncRun).where(SyncRun.connection_id == row.id, SyncRun.source == "service")
    ).all()
    assert service_runs == [] and due(row, service_runs, now())
    # the file shows every fill up to the end of its last day, 2024-03-04, and no later
    assert facts_of(db, ann.id)[0].synced_at == datetime(2024, 3, 5, 5, tzinfo=UTC)


def test_a_file_hides_neither_a_refused_token_nor_the_schedule(api, db, ann, engine, live_settings):
    """After the service refused the token, a loaded file keeps the warning and the worker waits."""
    from datetime import timedelta

    from app.sync.worker import tick

    connected(api)
    row = db.scalar(select(ConnectionRow).where(ConnectionRow.owner_id == ann.id))
    refused = now() - timedelta(minutes=5)
    db.add(
        SyncRun(owner_id=ann.id, connection_id=row.id, started_at=refused, finished_at=refused,
                status="failed", error="IBKR refused the request.", auth_failed=True)
    )  # fmt: skip
    db.commit()
    assert load(api, GOOD).status_code == 201
    assert api.get("/api/sync/status").json()["warnings"]["token"] == {"rejected": True}
    # trying the same token again cannot work: the worker does not sync
    connector = ScriptedConnector(GOOD)
    tick(engine, live_settings, connector)
    assert connector.periods == []
    # had the worker read the file's run, the token failure would look older than a good run
