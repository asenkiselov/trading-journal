"""Restore into an empty journal, and try the newest backup without touching anything."""

import hashlib
import json
import os
import secrets
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.backup import archive, dump, manifest, store
from app.backup.archive import safe
from app.backup.errors import BackupError
from app.backup.manifest import counts as manifest_counts
from app.backup.manifest import totals
from app.backup.run import MARKER
from app.db import make_engine

BACKEND = Path(__file__).resolve().parents[2]
create_database, drop_database = dump.create_database, dump.drop_database


def _alembic(settings):
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    config.attributes["settings"] = settings
    return config


def known_versions():
    return {r.revision for r in ScriptDirectory.from_config(_alembic(None)).walk_revisions()}


def _require_empty(engine, settings):
    with engine.connect() as connection:
        holds = any(manifest.counts(connection).values())
    files = any(p.is_file() for f in archive.FOLDERS for p in (settings.data_dir / f).rglob("*"))
    if holds or files:
        raise BackupError(
            "The journal to restore into is not empty. Nothing was changed. "
            "Restore into a new database and data folder."
        )


def _clear(engine):
    with engine.begin() as connection:
        connection.execute(text("drop schema public cascade"))
        connection.execute(text("create schema public"))


def _write(path, content):
    missing = [p for p in path.parents if not p.exists()]
    for folder in reversed(missing):
        folder.mkdir(mode=0o700)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
        handle.write(content)


@contextmanager
def alone(engine):
    """One restore at a time into a database, or one would undo the other's work."""
    key = func.hashtextextended("restore", 0)
    with engine.connect() as guard:
        got = guard.execute(select(func.pg_try_advisory_lock(key))).scalar()
        guard.commit()
        if not got:
            raise BackupError("A restore is already running.")
        try:
            yield
        finally:
            guard.execute(select(func.pg_advisory_unlock(key)))
            guard.commit()


def _database(connection):
    """A number that stays with a database when it is renamed, and is never another's."""
    return connection.scalar(
        text("select oid::bigint from pg_database where datname = current_database()")
    )


def _put_there_by_a_restore(engine, marker):
    """Whether this database holds only what the restore that left the marker loaded."""
    try:
        note = json.loads(marker.read_text())
        wanted, journal = note["database"], note["journal"]
    except (ValueError, KeyError, TypeError):
        return False
    with engine.connect() as connection:
        if _database(connection) != wanted:
            return False
        if not connection.scalar(text("select to_regclass('public.users')")):
            return True
        first = connection.scalar(text("select id from users order by created_at, id limit 1"))
    return first is None or first.hex[:8] == journal


def _mark(engine, marker, journal):
    with engine.connect() as connection:
        note = {"database": _database(connection), "journal": journal}
    marker.touch(mode=0o600)
    marker.write_text(json.dumps(note))


def _undo(engine, settings):
    """Back to empty. Only ever called on what a restore itself put there."""
    for folder in archive.FOLDERS:
        shutil.rmtree(settings.data_dir / folder, ignore_errors=True)
    for left in settings.data_dir.glob(".restoring-*"):
        shutil.rmtree(left, ignore_errors=True)
    _clear(engine)
    (settings.data_dir / MARKER).unlink(missing_ok=True)


def restore(settings, path, passphrase):
    """Return the backup's manifest. On any failure the target is left empty."""
    about = archive.verify(path, passphrase)
    if about["version"] not in known_versions():
        raise BackupError(
            "The backup was made by a newer version of the app. Update the app first."
        )
    engine = make_engine(settings)
    try:
        with alone(engine):
            _restore_into(engine, settings, path, passphrase, about)
    finally:
        engine.dispose()
    return about


def _restore_into(engine, settings, path, passphrase, about):
    marker = settings.data_dir / MARKER
    if marker.exists():  # an earlier restore was cut off; the app refused to start
        if not _put_there_by_a_restore(engine, marker):
            raise BackupError(
                "An earlier restore left its mark, but what is here now was not put there by "
                "it. Nothing was changed. Move this journal aside by hand (see the README)."
            )
        _undo(engine, settings)
    _require_empty(engine, settings)
    settings.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    _mark(engine, marker, about["journal"])
    try:
        staging = Path(tempfile.mkdtemp(prefix=".restoring-", dir=settings.data_dir))
        _fill(engine, settings, path, passphrase, about, staging)
        shutil.rmtree(staging)
    except BaseException:
        _undo(engine, settings)
        raise
    marker.unlink()


def _fill(engine, settings, path, passphrase, about, staging):
    database = None
    for name, content in archive.members(path, passphrase):
        if name == archive.DUMP:
            database = content
        elif name != archive.MANIFEST:
            if not safe(name):
                raise BackupError("The backup holds a file with an unexpected name.")
            _write(staging / name, content)
    _clear(engine)
    dump.load(settings, database)

    # counts first, as an upgrade may add rows of its own
    with engine.connect() as connection:
        restored = manifest_counts(connection)
    different = [
        f"{name} ({restored.get(name)} for {wanted})"
        for name, wanted in about["counts"].items()
        if restored.get(name) != wanted
    ]
    command.upgrade(_alembic(settings), "head")
    with Session(engine) as db:
        money = totals(db)
    different += [
        f"totals of {name}" for name, wanted in about["totals"].items() if money.get(name) != wanted
    ]
    different += [
        name
        for name, wanted in about["files"].items()
        if hashlib.sha256((staging / name).read_bytes()).hexdigest() != wanted
    ]
    if different:
        raise BackupError("The restored journal differs from the backup: " + ", ".join(different))

    for folder in archive.FOLDERS:
        if (staging / folder).exists():
            target = settings.data_dir / folder
            shutil.rmtree(target, ignore_errors=True)  # holds no files, as checked
            (staging / folder).rename(target)


def try_newest(settings, passphrase):
    """Restore the newest backup into a throwaway database and folder, then remove both."""
    newest = store.newest(settings.backup_dir)
    if not newest:
        raise BackupError("There is no backup yet.")
    name = f"journal_trial_{secrets.token_hex(4)}"
    with tempfile.TemporaryDirectory() as folder:
        trial = settings.model_copy(update={"db_name": name, "data_dir": Path(folder) / "data"})
        dump.create_database(settings, name)
        try:
            return restore(trial, newest, passphrase)
        finally:
            dump.drop_database(settings, name)
