"""The account command: python -m app.users create|reset <username>"""

import argparse
import getpass
import re
import sys

from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as DbSession

from app import passwords
from app.db import make_engine
from app.journal.models import STARTING_LISTS
from app.models import Session, User
from app.settings import Settings, SettingsError

USERNAME_PATTERN = r"^[A-Za-z0-9._-]{1,64}$"


class AccountError(Exception):
    pass


def find_user(db, username, lock=False):
    query = select(User).where(func.lower(User.username) == username.lower())
    return db.scalar(query.with_for_update() if lock else query)


def _check(password):
    if not passwords.MIN_LENGTH <= len(password) <= passwords.MAX_LENGTH:
        raise AccountError(
            f"The password needs {passwords.MIN_LENGTH} to {passwords.MAX_LENGTH} characters."
        )


def create_user(db, username, password):
    if not re.fullmatch(USERNAME_PATTERN, username):
        raise AccountError("Use letters, digits, dot, dash or underscore for the username.")
    _check(password)
    if find_user(db, username):
        raise AccountError("That username already exists.")
    user = User(username=username, password_hash=passwords.hash_password(password))
    db.add(user)
    db.flush()
    for model, names in STARTING_LISTS.items():
        db.add_all(model(owner_id=user.id, name=name) for name in names)
    db.commit()
    return user


def reset_password(db, username, password):
    """Also signs the account out everywhere and removes any lock."""
    _check(password)
    user = find_user(db, username, lock=True)
    if not user:
        raise AccountError("There is no such user.")
    user.password_hash = passwords.hash_password(password)
    user.failed_count, user.locked_until = 0, None
    db.execute(delete(Session).where(Session.owner_id == user.id))
    db.commit()


def _read_password(from_stdin):
    if from_stdin:
        return sys.stdin.readline().rstrip("\n")
    password = getpass.getpass("New password: ")
    if getpass.getpass("Type it again: ") != password:
        raise AccountError("The two passwords do not match.")
    return password


def main(argv=None, settings=None):
    parser = argparse.ArgumentParser(prog="python -m app.users")
    parser.add_argument("action", choices=["create", "reset"])
    parser.add_argument("username")
    parser.add_argument("--password-stdin", action="store_true", help="for automated tests")
    args = parser.parse_args(argv)
    try:
        settings = settings or Settings.load()
        password = _read_password(args.password_stdin)
        with DbSession(make_engine(settings)) as db:
            action = create_user if args.action == "create" else reset_password
            action(db, args.username, password)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("The database could not be used. Is it running?", file=sys.stderr)
        return 1
    except (AccountError, SettingsError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Done: {args.action} {args.username}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
