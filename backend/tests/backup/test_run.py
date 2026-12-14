"""SYNC-P0-018, 020: when backups run, how many are kept and what is recorded."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.backup import archive, run, store
from app.backup.models import BackupRun
from app.main import create_app
from app.users import create_user

NOW = datetime(2024, 3, 10, 12, tzinfo=UTC)


def record(hours_ago, status="ok", **more):
    return BackupRun(started_at=NOW - timedelta(hours=hours_ago), status=status, **more)


@pytest.mark.parametrize(
    ("runs", "due"),
    [
        ([], True),
        ([record(23)], False),
        ([record(24)], True),
        ([record(30), record(0.5, "failed")], False),
        ([record(30), record(1.5, "failed")], True),
        ([record(2), record(1.5, "failed")], False),
        ([record(0.1, "running")], False),
        ([record(2, "partial")], False),
        ([record(25, "partial")], True),
    ],
)
def test_once_a_day_and_an_hour_after_a_failure(runs, due):
    assert run.due(runs, NOW) == due


OTHER = "0" * 8


def named(day, journal=OTHER):
    return f"journal-202403{day:02d}-120000-{journal}.tjbk"


def test_only_old_backups_of_its_own_are_removed(tmp_path):
    for day in range(1, 32):
        (tmp_path / named(day)).write_bytes(b"x")
    (tmp_path / "holiday.jpg").write_bytes(b"x")
    (tmp_path / "journal-notes.txt").write_bytes(b"x")
    (tmp_path / named(1, "f" * 8)).write_bytes(b"x")  # another journal's
    store.prune(tmp_path, OTHER)
    left = sorted(p.name for p in tmp_path.iterdir())
    assert named(1) not in left and named(2) in left and len(left) == 33
    assert named(1, "f" * 8) in left


def runs(db):
    db.expire_all()
    return db.scalars(select(BackupRun).order_by(BackupRun.started_at)).all()


def test_a_backup_is_checked_and_recorded(engine, db, settings, journal):
    assert run.run_backup(engine, settings) == "ok"
    (made,) = settings.backup_dir.iterdir()
    (row,) = runs(db)
    assert store.NAME.fullmatch(made.name)
    assert (row.status, row.size, row.error) == ("ok", made.stat().st_size, None)


@pytest.mark.parametrize("fault", ["no folder", "no passphrase", "short passphrase", "bad copy"])
def test_a_failure_is_recorded_and_removes_nothing(
    engine, db, settings, journal, fault, monkeypatch
):
    for day in range(1, 31):
        (settings.backup_dir / named(day)).write_bytes(b"x")
    target = settings
    if fault == "no folder":
        target = settings.model_copy(update={"backup_dir": settings.backup_dir / "gone"})
    if fault == "no passphrase":
        (settings.secrets_dir / "backup-passphrase").unlink()
    if fault == "short passphrase":
        (settings.secrets_dir / "backup-passphrase").write_text("short")
    if fault == "bad copy":

        def broken(*_):
            raise OSError("/private/path/that must not be shown")

        monkeypatch.setattr(archive, "verify", broken)
    assert run.run_backup(engine, target) == "failed"
    (row,) = runs(db)
    assert row.status == "failed" and row.error and "/" not in row.error
    assert len(list(settings.backup_dir.iterdir())) == 30
    assert not (settings.backup_dir / "gone").exists()


def test_one_at_a_time(engine, settings, journal):
    with run.turn(engine) as mine:
        assert mine
        assert run.run_backup(engine, settings) is None


def status(settings):
    client = TestClient(
        create_app(settings),
        base_url="http://127.0.0.1",
        headers={"origin": "http://127.0.0.1"},
    )
    assert client.get("/api/backup/status").status_code == 401
    client.post("/api/sessions", json={"username": "ann", "password": "made-up-password-1"})
    answer = client.get("/api/backup/status")
    assert answer.status_code == 200
    return answer.json()


def test_the_screen_is_told_when_it_is_overdue(engine, db, settings):
    create_user(db, "ann", "made-up-password-1")
    nothing = status(settings)
    assert nothing == {
        "enabled": True,
        "overdue": True,
        "lastSuccess": None,
        "lastSize": None,
        "lastError": None,
    }
    for hours, overdue in ((1, False), (47, False), (49, True), (1, False)):
        db.execute(BackupRun.__table__.delete())
        moment = datetime.now(UTC) - timedelta(hours=hours)
        db.add(BackupRun(started_at=moment, finished_at=moment, status="ok", size=5))
        db.commit()
        assert status(settings)["overdue"] == overdue
    db.add(
        BackupRun(started_at=datetime.now(UTC), status="failed", error="The folder is not there.")
    )
    db.commit()
    assert status(settings)["lastError"] == "The folder is not there."
    off = status(settings.model_copy(update={"backup_dir": None}))
    assert (off["enabled"], off["overdue"]) == (False, False)
    db.execute(BackupRun.__table__.delete())
    db.add(BackupRun(started_at=datetime.now(UTC), finished_at=datetime.now(UTC), status="ok"))
    db.commit()
    real = settings.model_copy(update={"backup_dir": None, "env_name": "real"})
    assert (status(real)["enabled"], status(real)["overdue"]) == (True, True)


def mine(settings, journal):
    return journal["owner"].hex[:8]


def test_an_incomplete_backup_is_kept_but_removes_nothing(engine, db, settings, journal):
    for day in range(1, 31):
        (settings.backup_dir / named(day, mine(settings, journal))).write_bytes(b"x")
    (settings.data_dir / journal["picture"]).unlink()
    assert run.run_backup(engine, settings) == "partial"
    (row,) = runs(db)
    assert "1" in row.error and len(list(settings.backup_dir.iterdir())) == 31
    assert store.newest(settings.backup_dir).name.endswith("-partial.tjbk")
    told = status(settings)
    assert told["overdue"] is True and told["lastError"] == row.error


def test_an_empty_journal_is_not_backed_up(engine, db, settings):
    (settings.backup_dir / named(1)).write_bytes(b"x")
    assert run.run_backup(engine, settings) == "failed"
    assert "empty" in runs(db)[0].error
    assert [p.name for p in settings.backup_dir.iterdir()] == [named(1)]


def test_a_new_journal_never_removes_an_older_ones_backups(engine, db, settings):
    for day in range(1, 31):
        (settings.backup_dir / named(day)).write_bytes(b"x")
    create_user(db, "ann", "made-up-password-1")
    assert run.run_backup(engine, settings) == "ok"
    assert len(list(settings.backup_dir.iterdir())) == 31


@pytest.mark.parametrize("stored", ["пароль за архива", "tab\there is not wanted"])
def test_a_passphrase_that_may_not_type_back_is_refused(engine, db, settings, journal, stored):
    (settings.secrets_dir / "backup-passphrase").write_text(stored)
    assert run.run_backup(engine, settings) == "failed"
    assert "letters" in runs(db)[0].error


def test_an_unfinished_restore_is_not_backed_up(engine, db, settings, journal):
    (settings.data_dir / ".restore-incomplete").write_text("")
    assert run.run_backup(engine, settings) == "failed"
    assert list(settings.backup_dir.iterdir()) == []


def test_incomplete_backups_are_limited_without_touching_complete_ones(tmp_path):
    for day in range(1, 32):
        (tmp_path / named(day)).write_bytes(b"x")
        (tmp_path / named(day).replace(".tjbk", "-partial.tjbk")).write_bytes(b"x")
    store.prune(tmp_path, OTHER)
    left = [p.name for p in tmp_path.iterdir()]
    assert sum(n.endswith("-partial.tjbk") for n in left) == 30 and len(left) == 60


def test_a_later_failure_does_not_hide_that_files_are_missing(engine, db, settings, journal):
    (settings.data_dir / journal["picture"]).unlink()
    for moment, state in ((2, "ok"), (1, "partial"), (0, "failed")):
        when = datetime.now(UTC) - timedelta(minutes=moment)
        db.add(BackupRun(started_at=when, finished_at=when, status=state))
    db.commit()
    assert status(settings)["overdue"] is True


def test_a_passphrase_the_keychain_hands_back_as_hex_is_refused(engine, db, settings, journal):
    (settings.secrets_dir / "backup-passphrase").write_text("пароль за архива".encode().hex())
    assert run.run_backup(engine, settings) == "failed"
    (settings.secrets_dir / "backup-passphrase").write_text("0f1e2d3c4b5a69788796a5b4c3d2e1f0")
    db.execute(BackupRun.__table__.delete())
    db.commit()
    assert run.run_backup(engine, settings) == "ok"
