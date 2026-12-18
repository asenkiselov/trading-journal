"""SYNC-P0-019 and spec property 7: a restored journal is the same journal."""

import pytest
from alembic import command
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.backup import archive, restore, run
from app.backup.errors import BackupError
from app.db import make_engine
from app.journal import views
from app.journal.models import StopEvent, TradeRow, TrancheRow
from app.models import now

from .conftest import PASSPHRASE


@pytest.fixture
def backup(engine, settings, journal, tmp_path):
    target = tmp_path / "one.tjbk"
    archive.create(engine, settings, PASSPHRASE, target)
    return target


def totals(settings):
    engine = make_engine(settings)
    with Session(engine) as db:
        row = db.scalar(select(TradeRow))
        journal = views.Journal(db, row.owner_id)
        found = journal.detail(row)
    engine.dispose()
    return found


def tables(settings):
    engine = make_engine(settings)
    with engine.connect() as connection:
        found = connection.scalar(
            text("select count(*) from pg_tables where schemaname = 'public'")
        )
    engine.dispose()
    return found


def test_the_drill(settings, fresh, backup):
    restore.restore(fresh, backup, PASSPHRASE)
    assert totals(fresh) == totals(settings)
    assert totals(fresh)["tranches"][0]["key"] == "group:made-up"  # the grouping choice came back
    for folder in ("attachments", "reports"):
        ours = {p.relative_to(settings.data_dir): p.read_bytes() for p in files(settings, folder)}
        theirs = {p.relative_to(fresh.data_dir): p.read_bytes() for p in files(fresh, folder)}
        assert ours and ours == theirs
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in files(fresh, "attachments"))


def files(settings, folder):
    return [p for p in (settings.data_dir / folder).rglob("*") if p.is_file()]


def test_never_over_a_journal_that_holds_something(settings, fresh, backup):
    with pytest.raises(BackupError, match="not empty"):
        restore.restore(settings, backup, PASSPHRASE)
    (fresh.data_dir / "reports").mkdir(parents=True)
    (fresh.data_dir / "reports" / "old.xml").write_bytes(b"x")
    with pytest.raises(BackupError, match="not empty"):
        restore.restore(fresh, backup, PASSPHRASE)
    assert tables(fresh) == 0


def test_a_wrong_passphrase_changes_nothing(fresh, backup):
    with pytest.raises(BackupError):
        restore.restore(fresh, backup, "wrong")
    assert tables(fresh) == 0 and not fresh.data_dir.exists()


def test_a_difference_is_named_and_nothing_stays(fresh, backup, monkeypatch):
    real = restore.manifest_counts
    monkeypatch.setattr(restore, "manifest_counts", lambda c: real(c) | {"fills": 99})
    with pytest.raises(BackupError, match="fills"):
        restore.restore(fresh, backup, PASSPHRASE)
    assert tables(fresh) == 0 and files(fresh, "attachments") == []


def test_a_late_failure_leaves_nothing_and_can_be_retried(fresh, backup, monkeypatch):
    real = restore.Path.rename

    def reports_cannot_move(path, target):
        if path.name == "reports":
            raise OSError("disk full")
        return real(path, target)

    monkeypatch.setattr(restore.Path, "rename", reports_cannot_move)
    with pytest.raises(OSError, match="disk full"):
        restore.restore(fresh, backup, PASSPHRASE)
    assert tables(fresh) == 0 and files(fresh, "attachments") == []
    monkeypatch.undo()
    restore.restore(fresh, backup, PASSPHRASE)


def cut_off(fresh, backup, monkeypatch):
    """A restore that dies with everything in place and the marker still there."""
    monkeypatch.setattr(restore.Path, "unlink", lambda *a, **k: None)
    restore.restore(fresh, backup, PASSPHRASE)
    monkeypatch.undo()
    assert (fresh.data_dir / restore.MARKER).exists()


def test_a_restore_that_was_cut_off_is_started_again(fresh, backup, monkeypatch):
    cut_off(fresh, backup, monkeypatch)
    restore.restore(fresh, backup, PASSPHRASE)
    assert not (fresh.data_dir / restore.MARKER).exists()
    assert files(fresh, "attachments") and not list(fresh.data_dir.glob(".restoring-*"))


def test_an_older_backup_is_upgraded(settings, fresh, tmp_path):
    old = settings.model_copy(
        update={"db_name": "journal_old_tests", "data_dir": tmp_path / "old-data"}
    )
    restore.drop_database(settings, old.db_name)
    restore.create_database(settings, old.db_name)
    try:
        command.upgrade(restore._alembic(old), "0005")
        engine = make_engine(old)
        with engine.begin() as connection:
            connection.execute(
                text(
                    "insert into users (id, username, password_hash) "
                    "values (gen_random_uuid(), 'old', 'x')"
                )
            )
        archive.create(engine, old, PASSPHRASE, tmp_path / "old.tjbk")
        engine.dispose()
    finally:
        restore.drop_database(settings, old.db_name)
    assert restore.restore(fresh, tmp_path / "old.tjbk", PASSPHRASE)["version"] == "0005"
    assert tables(fresh) > 1


def test_a_journal_is_backed_up_before_its_upgrade(
    engine, db, settings, journal, fresh, tmp_path, alembic_config
):
    """The new version makes the backup while the database still has the older tables."""
    tranche = db.scalar(select(TrancheRow))
    db.add(
        StopEvent(
            owner_id=journal["owner"],
            tranche_id=tranche.id,
            kind="original",
            price=9,
            effective_at=now(),
            author="ann",
        )
    )
    db.commit()
    command.downgrade(alembic_config, "0009")
    target = tmp_path / "before.tjbk"
    assert archive.create(engine, settings, PASSPHRASE, target)["version"] == "0009"
    restore.restore(fresh, target, PASSPHRASE)
    # the tables of 0010, 0011, 0012, 0013, 0014, 0015, 0016 and 0018 (0017 only adds a column)
    assert tables(fresh) == tables(settings) + 3 + 6 + 2 + 4 + 1 + 1 + 1 + 1
    command.upgrade(alembic_config, "head")
    assert totals(fresh) == totals(settings)


def test_a_newer_backup_is_refused(fresh, backup, monkeypatch):
    monkeypatch.setattr(restore, "known_versions", lambda: {"0001"})
    with pytest.raises(BackupError, match="newer"):
        restore.restore(fresh, backup, PASSPHRASE)
    assert tables(fresh) == 0


@pytest.mark.parametrize("name", ["../x", "reports/../../x", "/etc/x", "other/x", "reports/a b"])
def test_unpacking_cannot_leave_the_folder(name):
    assert not restore.safe(name)


def test_the_newest_backup_can_be_tried_without_touching_anything(engine, settings, journal):
    with pytest.raises(BackupError, match="no backup"):
        restore.try_newest(settings, PASSPHRASE)
    assert run.run_backup(engine, settings) == "ok"
    before = totals(settings)
    report = restore.try_newest(settings, PASSPHRASE)
    assert report["counts"]["fills"] == 2
    assert totals(settings) == before
    with engine.connect() as connection:
        left = connection.scalar(
            text("select count(*) from pg_database where datname like 'journal_trial%'")
        )
    assert left == 0


def users(settings):
    engine = make_engine(settings)
    with engine.connect() as connection:
        found = connection.scalars(text("select username from users order by 1")).all()
    engine.dispose()
    return found


@pytest.mark.parametrize("change", ["other journal", "other database", "bare marker"])
def test_a_marker_never_removes_what_no_restore_put_there(fresh, backup, monkeypatch, change):
    cut_off(fresh, backup, monkeypatch)
    marker = fresh.data_dir / restore.MARKER
    if change == "other journal":
        engine = make_engine(fresh)
        with engine.begin() as connection:
            connection.execute(text("delete from attachments"))
            connection.execute(text("truncate users cascade"))
            connection.execute(
                text(
                    "insert into users (id, username, password_hash) "
                    "values ('00000000-0000-4000-8000-000000000001', 'original', 'x')"
                )
            )
        engine.dispose()
    if change == "other database":  # as when an old one is renamed into its place
        marker.write_text(marker.read_text().replace('"database": ', '"database": 9'))
    if change == "bare marker":
        marker.write_text("")
    before = users(fresh)
    with pytest.raises(BackupError, match="by hand"):
        restore.restore(fresh, backup, PASSPHRASE)
    assert users(fresh) == before and files(fresh, "attachments")


def test_only_one_restore_at_a_time(fresh, backup):
    engine = make_engine(fresh)
    with restore.alone(engine):
        with pytest.raises(BackupError, match="already running"):
            restore.restore(fresh, backup, PASSPHRASE)
    engine.dispose()
    assert tables(fresh) == 0 and not fresh.data_dir.exists()
