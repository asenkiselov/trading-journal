"""SYNC-P0-018, 003: what a backup holds and what it never holds."""

import io
import json
import tarfile

import pytest
from sqlalchemy import text

from app.backup import archive, cipher
from app.backup.errors import BackupError

from .conftest import PASSPHRASE


def members(path):
    with path.open("rb") as handle:
        reader = cipher.DecryptReader(handle, PASSPHRASE)
        with tarfile.open(fileobj=io.BytesIO(reader.read(-1))) as tar:
            return {m.name: tar.extractfile(m).read() for m in tar.getmembers()}


def test_holds_database_files_and_manifest(engine, settings, journal, tmp_path):
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into sessions (token_hash, owner_id, expires_at) "
                "values ('made-up-session-hash', :owner, now())"
            ),
            {"owner": journal["owner"]},
        )
    target = tmp_path / "one.tjbk"
    manifest = archive.create(engine, settings, PASSPHRASE, target)
    found = members(target)
    assert manifest["missing"] == []
    assert journal["picture"] in found and any(n.startswith("reports/") for n in found)
    assert found["db.dump"].startswith(b"PGDMP")
    assert json.loads(found["manifest.json"]) == manifest
    assert manifest["counts"]["fills"] == 2 and manifest["counts"]["sessions"] == 0
    assert manifest["totals"]["ann"]["net"] == "8.00"
    assert set(manifest["files"]) == {n for n in found if "/" in n}
    everything = b"".join(found.values())
    assert b"made-up-session-hash" not in everything and PASSPHRASE.encode() not in everything
    assert archive.verify(target, PASSPHRASE) == manifest
    assert target.stat().st_mode & 0o777 == 0o600
    assert sorted(p.name for p in tmp_path.iterdir()) == ["data", "drive", "one.tjbk", "secrets"]


def test_a_file_the_journal_refers_to_but_lacks_is_reported(engine, settings, journal, tmp_path):
    (settings.data_dir / journal["picture"]).unlink()
    manifest = archive.create(engine, settings, PASSPHRASE, tmp_path / "one.tjbk")
    assert manifest["missing"] == [journal["picture"]]


def test_a_failed_dump_leaves_no_file(engine, settings, journal, tmp_path):
    broken = settings.model_copy(update={"pg_exec": "false"})
    with pytest.raises(BackupError):
        archive.create(engine, broken, PASSPHRASE, tmp_path / "one.tjbk")
    assert not (tmp_path / "one.tjbk").exists()


def test_a_change_while_the_backup_is_made_is_in_neither(
    engine, settings, journal, tmp_path, monkeypatch
):
    real = archive.dump.dump

    def a_sync_starts_first(*args):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "insert into setups (id, owner_id, name) "
                    "values (gen_random_uuid(), :owner, 'late')"
                ),
                {"owner": journal["owner"]},
            )
        return real(*args)

    monkeypatch.setattr(archive.dump, "dump", a_sync_starts_first)
    target = tmp_path / "one.tjbk"
    manifest = archive.create(engine, settings, PASSPHRASE, target)
    with engine.connect() as connection:
        now = connection.scalar(text("select count(*) from setups"))
    assert manifest["counts"]["setups"] == now - 1
    assert b"late" not in archive.dump._run(
        settings,
        "pg_restore",
        "--data-only",
        "-t",
        "setups",
        "-f",
        "-",
        data=members(target)["db.dump"],
    )


def test_a_damaged_file_counts_as_missing(engine, settings, journal, tmp_path):
    (settings.data_dir / journal["picture"]).write_bytes(b"something else")
    manifest = archive.create(engine, settings, PASSPHRASE, tmp_path / "one.tjbk")
    assert manifest["missing"] == [journal["picture"]]


def test_files_the_journal_did_not_make_are_left_out(engine, settings, journal, tmp_path):
    folder = (settings.data_dir / journal["picture"]).parent
    for stray in (".DS_Store", "my notes.txt"):
        (folder / stray).write_bytes(b"x")
    manifest = archive.create(engine, settings, PASSPHRASE, tmp_path / "one.tjbk")
    assert not any("DS_Store" in name or " " in name for name in manifest["files"])
    assert not list(settings.data_dir.glob(".backup-*"))


def test_writers_do_not_wait_while_the_file_is_written(
    engine, settings, journal, tmp_path, monkeypatch
):
    real = archive.dump.dump

    def a_write_during_the_dump(*args):
        with engine.begin() as connection:
            free = connection.scalar(
                text("select pg_try_advisory_xact_lock(hashtextextended(:key, 0))"),
                {"key": str(journal["owner"])},
            )
        assert free, "the journal is still locked"
        (settings.data_dir / journal["picture"]).unlink()  # removed by the user just now
        return real(*args)

    monkeypatch.setattr(archive.dump, "dump", a_write_during_the_dump)
    manifest = archive.create(engine, settings, PASSPHRASE, tmp_path / "one.tjbk")
    assert manifest["missing"] == [] and journal["picture"] in manifest["files"]


def test_a_tool_that_hangs_is_given_up_on(engine, settings, journal, tmp_path, monkeypatch):
    monkeypatch.setattr(archive.dump, "TIMEOUT", 0.2)
    slow = settings.model_copy(update={"pg_exec": "sh -c 'sleep 5' --"})
    with pytest.raises(BackupError, match="too long"):
        archive.create(engine, slow, PASSPHRASE, tmp_path / "one.tjbk")
