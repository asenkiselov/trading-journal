"""API-P0-016, TD-007: the account command."""

import io

import pytest
from sqlalchemy import func, select

from app import passwords, users
from app.db import make_engine
from app.models import Session, User, now

GOOD = "made-up-password-1"


def run(monkeypatch, settings, *args, typed=GOOD):
    monkeypatch.setattr("sys.stdin", io.StringIO(typed + "\n"))
    return users.main([*args, "--password-stdin"], settings)


def test_create_stores_a_strong_hash_and_prints_no_password(monkeypatch, capsys, live_settings, db):
    assert run(monkeypatch, live_settings, "create", "ann") == 0
    user = db.scalar(select(User))
    assert user.password_hash.startswith("$argon2id$")
    assert passwords.verify(user.password_hash, GOOD)
    out = capsys.readouterr()
    assert GOOD not in out.out + out.err


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_password_length_is_enforced(monkeypatch, capsys, live_settings, db, password):
    assert run(monkeypatch, live_settings, "create", "ann", typed=password) == 1
    assert db.scalar(select(func.count()).select_from(User)) == 0
    assert password not in capsys.readouterr().err


def test_create_refuses_an_existing_name(monkeypatch, live_settings, db):
    assert run(monkeypatch, live_settings, "create", "ann") == 0
    assert run(monkeypatch, live_settings, "create", "ANN") == 1


def test_bad_username_is_refused(monkeypatch, live_settings, db):
    assert run(monkeypatch, live_settings, "create", "a b") == 1


def test_reset_changes_the_password_ends_sessions_and_unlocks(monkeypatch, live_settings, db):
    run(monkeypatch, live_settings, "create", "ann")
    user = db.scalar(select(User))
    user.locked_until, user.failed_count = now(), 3
    db.add(Session(token_hash="a" * 64, owner_id=user.id, expires_at=now()))
    db.commit()
    assert run(monkeypatch, live_settings, "reset", "ann", typed="another-password-2") == 0
    db.expire_all()
    user = db.scalar(select(User))
    assert passwords.verify(user.password_hash, "another-password-2")
    assert (user.locked_until, user.failed_count) == (None, 0)
    assert db.scalar(select(func.count()).select_from(Session)) == 0


def test_reset_of_unknown_user_fails(monkeypatch, live_settings, db):
    assert run(monkeypatch, live_settings, "reset", "nobody") == 1


def test_typed_passwords_must_match(monkeypatch, live_settings, db):
    answers = iter([GOOD, GOOD + "x"])
    monkeypatch.setattr("getpass.getpass", lambda _prompt: next(answers))
    assert users.main(["create", "ann"], live_settings) == 1


def test_cancelling_the_prompt_is_not_a_crash(monkeypatch, capsys, live_settings, db):
    def cancel(_prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr("getpass.getpass", cancel)
    assert users.main(["create", "ann"], live_settings) == 1
    assert "Cancelled" in capsys.readouterr().err


def test_a_database_failure_shows_no_values(monkeypatch, capsys, live_settings, engine):
    live_settings.db_port = 1
    assert run(monkeypatch, live_settings, "create", "ann") == 1
    err = capsys.readouterr().err
    assert "database" in err.lower() and "argon2" not in err and GOOD not in err


def test_database_errors_never_carry_parameters(live_settings):
    assert make_engine(live_settings).hide_parameters
