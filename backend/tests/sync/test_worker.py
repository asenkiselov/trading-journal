"""SYNC-P0-004: syncing at start, daily and on request, one at a time."""

import threading
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select

from app.journal.models import FillRecord
from app.sync import run, worker
from app.sync.connector import AuthError, NotAvailable, SyncError
from app.sync.models import RawReport, SyncRun
from tests.sync.conftest import ScriptedConnector
from tests.sync.fixtures import report, statement, trade

GOOD = report(statement(trades=[trade("e1", "BUY", 10, 5)]))


def sync(engine, live_settings, connection, connector, today=date(2024, 3, 5)):
    return run.run_sync(
        engine, live_settings, connection.id, connector, today=today, pause=lambda s: None
    )


def test_a_first_sync_loads_from_the_history_start(engine, live_settings, connection, rows):
    connector = ScriptedConnector(GOOD)
    assert sync(engine, live_settings, connection, connector) == "ok"
    assert connector.periods == [(date(2024, 3, 1), date(2024, 3, 5))]
    (done,) = rows(SyncRun)
    assert (done.status, done.counts["newFills"]) == ("ok", 1)
    (raw,) = rows(RawReport)
    assert (live_settings.data_dir / raw.path).read_bytes() == GOOD


def test_the_next_sync_overlaps_the_last_by_a_few_days(engine, live_settings, connection):
    sync(engine, live_settings, connection, ScriptedConnector(GOOD))
    connector = ScriptedConnector(GOOD)
    sync(engine, live_settings, connection, connector, today=date(2024, 3, 20))
    # five days before the last report's day, so every missed day is loaded
    assert connector.periods == [(date(2024, 3, 1), date(2024, 3, 20))]


def test_long_periods_are_split(engine, live_settings, connection, db):
    connection.history_start = date(2022, 1, 1)
    db.commit()
    connector = ScriptedConnector(GOOD, GOOD, GOOD)
    sync(engine, live_settings, connection, connector)
    assert len(connector.periods) == 3
    assert all((end - start).days <= 364 for start, end in connector.periods)
    assert connector.periods[1][0] == connector.periods[0][1] + timedelta(days=1)


def test_a_failed_sync_changes_nothing_but_says_why(engine, live_settings, connection, db, rows):
    connection.history_start = date(2022, 1, 1)
    db.commit()
    connector = ScriptedConnector(GOOD, SyncError("Could not reach IBKR (URLError)."))
    assert sync(engine, live_settings, connection, connector) == "failed"
    assert rows(FillRecord) == [] and rows(RawReport) == []
    (done,) = rows(SyncRun)
    assert done.error == "Could not reach IBKR (URLError)." and not done.auth_failed


def test_an_unexpected_error_is_recorded_without_its_text(engine, live_settings, connection, rows):
    connector = ScriptedConnector(RuntimeError("secret detail"))
    assert sync(engine, live_settings, connection, connector) == "failed"
    assert "secret" not in rows(SyncRun)[0].error


def test_only_one_sync_runs_at_a_time(engine, live_settings, connection, db, rows):
    key = func.hashtextextended(f"sync:{connection.id}", 0)
    with engine.connect() as other:
        other.execute(select(func.pg_advisory_lock(key)))
        assert sync(engine, live_settings, connection, ScriptedConnector(GOOD)) is None
        other.execute(select(func.pg_advisory_unlock(key)))
    assert rows(SyncRun) == []
    assert sync(engine, live_settings, connection, ScriptedConnector(GOOD)) == "ok"


def test_a_run_left_unfinished_is_marked_failed(engine, live_settings, connection, db, rows):
    db.add(
        SyncRun(
            owner_id=connection.owner_id,
            connection_id=connection.id,
            started_at=datetime(2024, 3, 1, tzinfo=UTC),
            status="running",
        )
    )
    db.commit()
    sync(engine, live_settings, connection, ScriptedConnector(GOOD))
    assert sorted(r.status for r in rows(SyncRun)) == ["failed", "ok"]


def past(connection, hours_ago, status="ok", auth_failed=False):
    return SyncRun(
        owner_id=connection.owner_id,
        connection_id=connection.id,
        started_at=datetime.now(UTC) - timedelta(hours=hours_ago),
        status=status,
        auth_failed=auth_failed,
    )


def test_when_a_sync_is_due(connection):
    moment = datetime.now(UTC)
    due = lambda runs, starting=False: worker.due(connection, runs, moment, starting)  # noqa: E731
    assert due([])
    assert not due([past(connection, 2)])
    assert due([past(connection, 2)], starting=True)
    assert due([past(connection, 25)])
    failed = past(connection, 0.5, "failed")
    assert not due([past(connection, 30), failed])  # not straight after a failure
    assert due([past(connection, 30), past(connection, 2, "failed")])
    assert not due([past(connection, 30), past(connection, 2, "failed", auth_failed=True)])
    connection.requested_at = moment
    assert due([past(connection, 30), failed]) and due([past(connection, 1, auth_failed=True)])


def test_a_pass_runs_what_is_due_and_survives_failures(engine, live_settings, connection, rows):
    broken = ScriptedConnector(AuthError("The token has expired."))
    worker.tick(engine, live_settings, broken, starting=True)
    assert rows(SyncRun)[0].auth_failed
    worker.tick(engine, live_settings, ScriptedConnector(), starting=False)
    assert len(rows(SyncRun)) == 1


def test_only_the_real_copy_talks_to_ibkr(live_settings):
    assert run.connector_for(live_settings).needs_token is False
    real = live_settings.model_copy(update={"env_name": "real"})
    assert run.connector_for(real).needs_token is True


def test_the_last_piece_of_a_long_period_is_never_only_a_weekend(
    engine, live_settings, connection, db
):
    connection.history_start = date(2023, 1, 1)
    db.commit()
    connector = ScriptedConnector(GOOD, GOOD)
    sync(engine, live_settings, connection, connector, today=date(2024, 1, 3))
    first, last = connector.periods
    assert last[1] == date(2024, 1, 3) and (last[1] - last[0]).days >= 13
    assert last[0] <= first[1] + timedelta(days=1)  # no day is left out


def test_moving_the_history_start_earlier_loads_it(engine, live_settings, connection, db):
    sync(engine, live_settings, connection, ScriptedConnector(GOOD), today=date(2024, 3, 20))
    connection.history_start = date(2024, 2, 1)
    db.commit()
    connector = ScriptedConnector(GOOD)
    sync(engine, live_settings, connection, connector, today=date(2024, 3, 21))
    assert connector.periods[0][0] == date(2024, 2, 1)
    again = ScriptedConnector(GOOD)
    sync(engine, live_settings, connection, again, today=date(2024, 3, 22))
    assert again.periods[0][0] > date(2024, 2, 1)  # loaded once is enough


def test_an_end_day_without_a_statement_steps_back(engine, live_settings, connection, rows):
    missing = NotAvailable("IBKR refused the request: 1003 Statement is not available.")
    connector = ScriptedConnector(missing, missing, GOOD)
    assert sync(engine, live_settings, connection, connector) == "ok"
    assert [end.day for _, end in connector.periods] == [5, 4, 3]
    assert len(rows(FillRecord)) == 1


def test_it_gives_up_after_a_week_without_a_statement(engine, live_settings, connection, db, rows):
    connection.history_start = date(2024, 1, 1)
    db.commit()
    missing = NotAvailable("IBKR refused the request: 1003 Statement is not available.")
    connector = ScriptedConnector(*[missing] * 20)
    assert sync(engine, live_settings, connection, connector) == "failed"
    assert len(connector.periods) == 8 and "1003" in rows(SyncRun)[0].error


def test_a_failing_backup_never_stops_the_worker(engine, live_settings, monkeypatch, tmp_path):
    def broken(*_):
        raise RuntimeError("boom")

    monkeypatch.setattr(worker, "run_if_due", broken)
    worker.back_up(engine, live_settings.model_copy(update={"backup_dir": tmp_path}))
    worker.back_up(engine, live_settings)  # no folder configured: nothing is tried


def test_the_loop_keeps_one_backup_going_beside_syncing(monkeypatch, live_settings):
    release, started, ticks = threading.Event(), [], []

    def stuck(*_):
        started.append(1)
        release.wait(5)

    def stop_after_three(_):
        if len(ticks) == 3:
            raise KeyboardInterrupt

    monkeypatch.setattr(worker.Settings, "load", lambda: live_settings)
    monkeypatch.setattr(worker, "tick", lambda *a, **k: ticks.append(1))
    monkeypatch.setattr(worker, "back_up", stuck)
    monkeypatch.setattr(worker.time, "sleep", stop_after_three)
    assert worker.main() == 0
    release.set()
    assert (len(ticks), len(started)) == (3, 1)
