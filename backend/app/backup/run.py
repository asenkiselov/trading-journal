"""One backup from start to finish, and when the next is due (SYNC-P0-018)."""

import os
from contextlib import contextmanager
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import secrets
from app.backup import archive, store
from app.backup.errors import BackupError
from app.backup.models import BackupRun
from app.models import User, now

EVERY = timedelta(hours=24)
AFTER_FAILURE = timedelta(hours=1)
MIN_PASSPHRASE = 12
ITEM = "backup-passphrase"
NO_FOLDER = "The backup folder is not there. Check that Google Drive is running."
# present while a restore is under way or after one was cut off
MARKER = ".restore-incomplete"


def _is_hex_of_text(value):
    """The Keychain hands back a passphrase with other letters as hex digits."""
    try:
        return not bytes.fromhex(value).decode().isascii()
    except ValueError:
        return False


def passphrase_of(settings):
    found = secrets.from_settings(settings).get(ITEM)
    # anything else may not come back the same from the Keychain and from the keyboard
    plain = found.isascii() and found.isprintable() and not _is_hex_of_text(found)
    if len(found) < MIN_PASSPHRASE or not plain:
        raise BackupError(
            f"The backup passphrase must be at least {MIN_PASSPHRASE} characters: "
            "English letters, digits, spaces and punctuation."
        )
    return found


def due(runs, moment):
    ordered = sorted(runs, key=lambda r: r.started_at)
    if not ordered:
        return True
    last = ordered[-1]
    saved = ("ok", "partial")
    if last.status not in saved and moment - last.started_at < AFTER_FAILURE:
        return False
    good = [r for r in ordered if r.status in saved]
    return not good or moment - good[-1].started_at >= EVERY


@contextmanager
def turn(engine):
    """True for the one that may back up now."""
    key = func.hashtextextended("backup", 0)
    with engine.connect() as guard:
        got = guard.execute(select(func.pg_try_advisory_lock(key))).scalar()
        guard.commit()
        try:
            yield got
        finally:
            if got:
                guard.execute(select(func.pg_advisory_unlock(key)))
                guard.commit()


def _back_up(engine, settings):
    """Return (status, size, a note). The new file counts only after it has been read back."""
    folder = settings.backup_dir
    if not folder or not folder.is_dir():
        raise BackupError(NO_FOLDER)
    if (settings.data_dir / MARKER).exists():
        raise BackupError("A restore was not finished. Run it again.")
    passphrase = passphrase_of(settings)
    with Session(engine) as db:
        if not db.scalar(select(User.id).limit(1)):
            raise BackupError("The journal is empty, so nothing was backed up.")
    store.remove_partials(folder)
    partial = folder / f"journal-new{store.PARTIAL}"
    try:
        about = archive.create(engine, settings, passphrase, partial)
        archive.verify(partial, passphrase)
        final = folder / store.new_name(about["journal"], incomplete=bool(about["missing"]))
        os.replace(partial, final)
    finally:
        partial.unlink(missing_ok=True)
    # older complete backups may be the only ones that still hold a missing file
    store.prune(folder, about["journal"])
    if about["missing"]:
        note = (
            f"Saved, but {len(about['missing'])} of the journal's files are missing or "
            "damaged. No complete backup was removed."
        )
        return "partial", final.stat().st_size, note
    return "ok", final.stat().st_size, None


def run_backup(engine, settings):
    """Return "ok", "partial" or "failed", or None if another backup is running."""
    with turn(engine) as mine:
        if not mine:
            return None
        with Session(engine) as db:
            for stale in db.scalars(select(BackupRun).where(BackupRun.status == "running")):
                stale.status, stale.error = "failed", "The backup was interrupted."
            run = BackupRun(started_at=now(), status="running")
            db.add(run)
            db.commit()
            try:
                run.status, run.size, run.error = _back_up(engine, settings)
            except Exception as error:
                run.status = "failed"
                known = isinstance(error, BackupError | secrets.SecretError)
                run.error = str(error) if known else f"The backup failed ({type(error).__name__})."
            run.finished_at = now()
            db.commit()
            return run.status


def run_if_due(engine, settings):
    with Session(engine) as db:
        runs = db.scalars(select(BackupRun).order_by(BackupRun.started_at.desc()).limit(50)).all()
    if due(runs, now()):
        return run_backup(engine, settings)
    return None
