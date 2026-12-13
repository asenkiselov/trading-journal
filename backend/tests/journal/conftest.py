import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.users import create_user

PASSWORD = "made-up-password-1"
ORIGIN = "http://127.0.0.1"


@pytest.fixture
def ann(db):
    return create_user(db, "ann", PASSWORD)


def signed_in(live_settings, name):
    client = TestClient(create_app(live_settings), base_url=ORIGIN, headers={"origin": ORIGIN})
    response = client.post("/api/sessions", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200
    return client


@pytest.fixture
def api(live_settings, ann):
    return signed_in(live_settings, "ann")


@pytest.fixture
def other_api(live_settings, db):
    create_user(db, "bob", PASSWORD)
    return signed_in(live_settings, "bob")
