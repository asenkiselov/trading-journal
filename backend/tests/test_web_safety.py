"""API-P0-003: other web pages cannot write, and nothing submitted is echoed."""

import pytest
from conftest import ORIGIN
from fastapi.testclient import TestClient

from app.main import create_app

BODY = {"username": "ann", "password": "made-up-password-1"}


@pytest.mark.parametrize(
    "origin",
    [None, "null", "http://evil.example.com", "http://127.0.0.1:9999", "https://127.0.0.1"],
)
def test_other_origins_cannot_write(live_settings, engine, origin):
    client = TestClient(create_app(live_settings), base_url=ORIGIN)
    headers = {"origin": origin} if origin else {}
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        response = client.request(method, "/api/sessions/current", headers=headers, json=BODY)
        assert response.status_code == 403, method
    assert client.post("/api/sessions", headers=headers, json=BODY).status_code == 403


def test_a_listed_origin_may_write(live_settings, engine):
    live_settings.allowed_origins = "http://127.0.0.1:5173, http://localhost:5173"
    client = TestClient(create_app(live_settings), base_url=ORIGIN)
    response = client.post("/api/sessions", headers={"origin": "http://localhost:5173"}, json=BODY)
    assert response.status_code == 401


def test_no_cors_headers(client):
    response = client.options("/api/sessions", headers={"origin": "http://evil.example.com"})
    assert not [h for h in response.headers if h.startswith("access-control-")]


@pytest.mark.parametrize(
    "body",
    [
        {"username": "ann", "password": "secret-value-" * 20},
        {"username": "ann", "password": ["secret-value-"]},
        {"password": "secret-value-"},
    ],
)
def test_submitted_values_are_not_echoed(client, body):
    response = client.post("/api/sessions", json=body)
    assert response.status_code == 422 and "secret-value-" not in response.text


def test_api_answers_are_not_cached(client):
    assert client.get("/api/health").headers["cache-control"] == "no-store"
