"""API-P0-016: signing in, sessions, expiry and lockout."""

from datetime import timedelta

import pytest
from conftest import ORIGIN
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import create_app
from app.models import Session, User, now
from app.users import create_user

PASSWORD = "made-up-password-1"
COOKIE = "tj_session_test"


@pytest.fixture
def ann(db):
    return create_user(db, "ann", PASSWORD)


def sign_in(client, username="ann", password=PASSWORD):
    return client.post("/api/sessions", json={"username": username, "password": password})


def who(client):
    return client.get("/api/sessions/current").json()["username"]


def count(db):
    return db.scalar(select(func.count()).select_from(Session))


def test_sign_in_and_out(client, db, ann):
    assert who(client) is None
    response = sign_in(client, "ANN")
    assert response.status_code == 200 and response.json() == {"username": "ann"}
    assert who(client) == "ann"
    token = client.cookies[COOKIE]
    assert db.scalar(select(Session.token_hash)) != token
    assert client.delete("/api/sessions/current").status_code == 204
    assert count(db) == 0
    client.cookies.set(COOKIE, token)
    assert who(client) is None


def test_cookie_flags(client, ann):
    cookie = sign_in(client).headers["set-cookie"].lower()
    assert cookie.startswith(COOKIE)
    for flag in ("httponly", "samesite=strict", "path=/"):
        assert flag in cookie
    assert "secure" not in cookie


def test_cookie_is_secure_when_set(live_settings, engine, ann):
    live_settings.cookie_secure = True
    client = TestClient(create_app(live_settings), base_url=ORIGIN, headers={"origin": ORIGIN})
    assert "secure" in sign_in(client).headers["set-cookie"].lower()


def test_each_sign_in_gets_a_new_session(client, db, ann):
    sign_in(client)
    first = client.cookies[COOKIE]
    sign_in(client)
    assert client.cookies[COOKIE] != first and count(db) == 1


def test_wrong_password_and_unknown_user_look_the_same(client, ann):
    wrong = sign_in(client, password="wrong-password-99")
    unknown = sign_in(client, username="nobody")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_five_failures_lock_the_account_for_a_while(client, db, ann):
    for _ in range(5):
        sign_in(client, password="wrong-password-99")
    assert sign_in(client).status_code == 401
    user = db.scalar(select(User))
    assert timedelta(minutes=4) < user.locked_until - now() <= timedelta(minutes=5)
    user.locked_until = now() - timedelta(seconds=1)
    db.commit()
    assert sign_in(client).status_code == 200


def test_success_clears_the_failure_count(client, db, ann):
    for _ in range(4):
        sign_in(client, password="wrong-password-99")
    assert sign_in(client).status_code == 200
    assert db.scalar(select(User.failed_count)) == 0


@pytest.mark.parametrize(
    "field,age", [("last_seen_at", timedelta(days=7, minutes=1)), ("expires_at", timedelta(0))]
)
def test_old_sessions_are_refused_and_cleared(client, db, ann, field, age):
    sign_in(client)
    row = db.scalar(select(Session))
    setattr(row, field, now() - age - timedelta(seconds=1))
    db.commit()
    assert who(client) is None
    # without the old cookie, only the age rules can remove the old row
    client.cookies.clear()
    sign_in(client)
    assert count(db) == 1


def test_a_session_lasts_at_most_thirty_days(client, db, ann):
    sign_in(client)
    row = db.scalar(select(Session))
    assert timedelta(days=29) < row.expires_at - now() <= timedelta(days=30)


def test_another_copy_of_the_app_accepts_the_session(client, live_settings, ann):
    sign_in(client)
    other = TestClient(create_app(live_settings), base_url=ORIGIN)
    other.cookies.set(COOKIE, client.cookies[COOKIE])
    assert who(other) == "ann"


@pytest.mark.parametrize("password", ["\ud800" * 12, "with\u0000nul-character"])
def test_odd_characters_do_not_break_sign_in(client, ann, password):
    body = '{"username":"ann","password":' + __import__("json").dumps(password) + "}"
    response = client.post(
        "/api/sessions", content=body, headers={"content-type": "application/json"}
    )
    assert response.status_code in (401, 422)
