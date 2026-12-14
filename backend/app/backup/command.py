"""By hand: python -m app.backup.command setup|now|list|test|restore <file>."""

import argparse
import getpass
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import secrets
from app.backup import restore, run, store
from app.backup.errors import BackupError
from app.backup.models import BackupRun
from app.db import make_engine
from app.settings import Settings, SettingsError

NOT_THERE = "The backup folder is not there. Check BACKUP_DIR and that Google Drive is running."


COMPLETE_ONE = "For everything, use the newest file whose name does not end in -partial."


def _folder(settings):
    if not settings.backup_dir or not settings.backup_dir.is_dir():
        raise BackupError(NOT_THERE)
    return settings.backup_dir


def _typed():
    return getpass.getpass("Backup passphrase: ").strip()


def _prove(settings):
    """The stored passphrase, once the user has typed the same one, as on a new Mac."""
    stored = run.passphrase_of(settings)
    if _typed() != stored:
        raise BackupError(
            "That is not the passphrase stored in the Keychain. Store it again, "
            "with the same command plus -U."
        )
    return stored


def _setup(settings):
    folder = settings.backup_dir
    if not folder:
        raise BackupError("Set BACKUP_DIR in .env to a folder inside your Google Drive.")
    if not folder.is_dir():
        raise BackupError(f"{folder} does not exist. Create it in Google Drive first.")
    try:
        _prove(settings)
    except secrets.SecretError:
        account = settings.keychain_account or "<keychain account>"
        raise BackupError(
            "No passphrase yet. Choose a long one, keep it somewhere other than this Mac, "
            "then run this yourself; it asks you to type it:\n"
            f"  security add-generic-password -a {account} "
            "-s trading-journal-backup-passphrase -w"
        ) from None
    print(f"Ready. Backups go to {folder}")


def _now(settings):
    engine = make_engine(settings)
    result = run.run_backup(engine, settings)
    if result is None:
        raise BackupError("A backup is already running.")
    with Session(engine) as db:
        last = db.scalar(select(BackupRun).order_by(BackupRun.started_at.desc()).limit(1))
        if result != "ok":
            raise BackupError(last.error)
        print(f"Backup saved and checked: {store.newest(settings.backup_dir).name}")


def _list(settings):
    found = store.backups(_folder(settings))
    if not found:
        print("There is no backup yet.")
    for path in found:
        print(f"{path.name}  {path.stat().st_size:,} bytes")


def _summary(about):
    print(f"Made {about['made'][:19]} UTC")
    for name, total in about["totals"].items():
        print(f"{name}: {total['trades']} trades, net {total['net']}")
    print(f"Files: {len(about['files'])}")
    if about["missing"]:
        print(f"Missing or damaged when it was made: {len(about['missing'])} files.")


def _test(settings):
    _folder(settings)
    about = restore.try_newest(settings, _prove(settings))
    _summary(about)
    if about["missing"]:
        print("The newest backup restores, but it is incomplete. " + COMPLETE_ONE)
    else:
        print("The newest backup restores with the same counts, totals and files.")


def _restore(settings, path):
    if not path or not path.is_file():
        raise BackupError("Give the backup file to restore.")
    about = restore.restore(settings, path, _typed())
    _summary(about)
    print("Restored, but the backup was incomplete." if about["missing"] else "Restored.")


def main():
    parser = argparse.ArgumentParser(prog="app.backup.command")
    parser.add_argument("action", choices=["setup", "now", "list", "test", "restore"])
    parser.add_argument("file", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        settings = Settings.load()
        if args.action == "restore":
            _restore(settings, args.file)
        else:
            {"setup": _setup, "now": _now, "list": _list, "test": _test}[args.action](settings)
    except (BackupError, SettingsError, secrets.SecretError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
