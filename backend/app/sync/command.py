"""The sync command: python -m app.sync.command setup|now|status|reprocess [--user NAME]"""

import argparse
import sys

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import make_engine
from app.journal.store import lock, owned
from app.models import User
from app.rules import breaks
from app.settings import Settings, SettingsError
from app.storage import LocalStorage
from app.sync import api, run
from app.sync.apply import apply
from app.sync.connector import SyncError
from app.sync.models import RawReport
from app.sync.status import status
from app.users import find_user


class CommandError(Exception):
    pass


def _user(db, name):
    if name:
        user = find_user(db, name)
    else:
        users = db.scalars(select(User).limit(2)).all()
        user = users[0] if len(users) == 1 else None
    if not user:
        raise CommandError("Say which account with --user (create one with scripts/user.sh).")
    return user


def _connection(db, user):
    connection = api.find(db, user.id)
    if not connection:
        raise CommandError("No connection yet: run setup first.")
    return connection


def _setup(db, user):
    query_id = input("Flex Query ID: ").strip()
    expires = input("Token expiry date (YYYY-MM-DD, empty if unknown): ").strip()
    start = input("Load history from (YYYY-MM-DD): ").strip()
    try:
        values = api.Connection(
            query_id=query_id, history_start=start, token_expires=expires or None
        )
    except ValidationError:
        raise CommandError(
            "Use digits for the query ID and dates like 2024-03-01, not in the future."
        ) from None
    api.save(db, user.id, values)
    db.commit()
    print("Saved. The token stays in the Keychain.")


def _reprocess(db, settings, user):
    connector, storage = run.connector_for(settings), LocalStorage(settings.data_dir)
    lock(db, user.id)
    query = owned(RawReport, user.id).order_by(RawReport.generated_at, RawReport.received_at)
    stored = db.scalars(query).all()
    for raw in stored:
        apply(db, user.id, raw.broker, connector.parse(storage.read(raw.path)))
    breaks.refresh(db, user.id)
    db.commit()
    print(f"Rebuilt from {len(stored)} stored reports.")


def _show(db, user):
    found = status(db, user.id, run.today())
    print(f"Last successful sync: {found['lastSuccess'] or 'never'}")
    if found["periodTo"]:
        print(f"Period: {found['periodFrom']} to {found['periodTo']}")
        print("Last sync: " + ", ".join(f"{k} {v}" for k, v in found["counts"].items()))
    if found["lastError"]:
        print(f"Last error: {found['lastError']}")
    warnings = found["warnings"]
    for d in warnings["positions"]:
        print(
            f"Position differs on {d['date']}: {d['symbol']} app {d['app']}, broker {d['broker']}"
        )
    for f in warnings["unassignedFees"]:
        print(f"Borrow fee with no short trade: {f['symbol']} {f['date']} {f['amount']}")
    for pair in warnings["possibleDuplicates"]:
        print(f"Entered twice? {pair['symbol']}, manual fill {pair['manualFillId']}")
    for line in warnings["skipped"]:
        print(f"Skipped: {line}")
    for t in warnings["hiddenTrades"]:
        print(
            f"Hidden, its fills were cancelled: {t['symbol']}, setup {t['setup'] or '-'}, "
            f"stops {', '.join(t['stops']) or '-'}, notes: {t['notes'] or '-'}"
        )
    if token := warnings["token"]:
        print(
            "The token was rejected: make a new one and save it in the Keychain."
            if token.get("rejected")
            else f"The token expires in {token['daysLeft']} days."
        )


def main(argv=None, settings=None):
    parser = argparse.ArgumentParser(prog="python -m app.sync.command")
    parser.add_argument("action", choices=["setup", "now", "status", "reprocess"])
    parser.add_argument("--user")
    args = parser.parse_args(argv)
    try:
        settings = settings or Settings.load()
        engine = make_engine(settings)
        with Session(engine) as db:
            user = _user(db, args.user)
            if args.action == "setup":
                _setup(db, user)
                return 0
            if args.action == "reprocess":
                _reprocess(db, settings, user)
                return 0
            outcome = "ok"
            if args.action == "now":
                connection_id = _connection(db, user).id
                db.commit()
                outcome = run.run_sync(engine, settings, connection_id)
                if outcome is None:
                    raise CommandError("A sync is already running.")
            _show(db, user)
            return 0 if outcome == "ok" else 1
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.", file=sys.stderr)
    except SQLAlchemyError:
        print("The database could not be used. Is it running?", file=sys.stderr)
    except (CommandError, SettingsError, SyncError, OSError) as error:
        print(error, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
