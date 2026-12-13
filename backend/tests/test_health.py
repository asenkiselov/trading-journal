"""Health check, local-only defaults and response headers (API-P0-001, API-P0-003)."""

import os

import pytest
from fastapi.testclient import TestClient

from app.db import database_is_up
from app.main import create_app
from app.settings import Settings


def client(settings, up=True, **kwargs):
    app = create_app(settings)
    app.dependency_overrides[database_is_up] = lambda: up
    return TestClient(app, base_url="http://127.0.0.1", **kwargs)


def test_healthy(settings):
    response = client(settings).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"app": "ok", "database": "ok"}


def test_database_down_is_503_without_details(settings):
    response = client(settings, up=False).get("/api/health")
    assert response.status_code == 503
    assert response.json() == {"app": "ok", "database": "unavailable"}


def test_unreachable_database_reports_unavailable_not_an_error(tmp_path):
    broken = Settings(
        env_name="test", db_name="journal_test", db_password="pw", db_port=1, data_dir=tmp_path
    )
    response = TestClient(create_app(broken), base_url="http://127.0.0.1").get("/api/health")
    assert response.status_code == 503


def test_listens_on_this_machine_only_by_default(settings):
    assert settings.host == "127.0.0.1"


def test_other_host_names_are_refused(settings):
    response = client(settings).get("/api/health", headers={"host": "evil.example.com"})
    assert response.status_code == 400


def test_nothing_is_loaded_from_other_sites(settings):
    response = client(settings).get("/api/health")
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert client(settings).get("/docs").status_code == 404


@pytest.mark.skipif("DB_PASSWORD" not in os.environ, reason="no database configured")
def test_real_database_connection(tmp_path):
    live = Settings.load(env_name="test", data_dir=tmp_path)
    response = TestClient(create_app(live), base_url="http://127.0.0.1").get("/api/health")
    assert response.json()["database"] == "ok"
