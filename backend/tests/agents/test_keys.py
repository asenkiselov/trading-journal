"""Task 1: agent keys are made, kept as hashes, stored outside the app and revoked."""

from sqlalchemy import select

from app.agents.models import AgentKey
from tests.agents.conftest import agent_client, make_key


def test_a_key_is_stored_outside_and_never_returned(api, db, live_settings, ann):
    view, key = make_key(api, live_settings)
    assert key.startswith("tj_") and len(key) == 46
    assert key not in api.get("/api/agent-keys").text
    assert key not in str(view)
    assert view["prefix"] == key[:8]
    assert view["item"] == f"trading-journal-agent-{ann.id.hex[:12]}-desk"
    row = db.scalars(select(AgentKey)).one()
    assert key not in (row.key_hash, row.prefix + "x")
    mode = (live_settings.secrets_dir / f"agent-{ann.id.hex[:12]}-desk").stat().st_mode & 0o777
    assert mode == 0o600


def test_names(api, live_settings):
    make_key(api, live_settings, "desk")
    assert api.post("/api/agent-keys", json={"name": "DESK"}).status_code == 422
    assert api.post("/api/agent-keys", json={"name": "desk"}).status_code == 409
    assert api.post("/api/agent-keys", json={"name": "x" * 33}).status_code == 422


def test_no_secret_store_no_key(api, db, live_settings, ann):
    from app.main import create_app

    plain = live_settings.model_copy(update={"secrets_dir": None, "keychain_account": None})
    from tests.journal.conftest import signed_in

    client = signed_in(plain, "ann")
    response = client.post("/api/agent-keys", json={"name": "desk"})
    assert response.status_code == 409
    assert db.scalars(select(AgentKey)).all() == []
    assert create_app  # keeps the import used


def test_revoke(api, live_settings):
    view, key = make_key(api, live_settings)
    agent = agent_client(live_settings, key)
    assert agent.get("/api/trades").status_code == 200
    assert api.post(f"/api/agent-keys/{view['id']}/revoke").status_code == 200
    assert agent.get("/api/trades").status_code == 401
    assert api.post(f"/api/agent-keys/{view['id']}/revoke").status_code == 409
    listed = api.get("/api/agent-keys").json()["items"][0]
    assert listed["revokedAt"] is not None and listed["lastUsedAt"] is not None
    # a revoked name stays taken, so old records keep one meaning
    assert api.post("/api/agent-keys", json={"name": "desk"}).status_code == 409


def test_an_agent_cannot_handle_keys(agent):
    assert agent.get("/api/agent-keys").status_code == 403
    assert agent.post("/api/agent-keys", json={"name": "other"}).status_code == 403


def test_keys_are_per_owner(api, other_api, live_settings):
    view, _ = make_key(api, live_settings)
    assert other_api.get("/api/agent-keys").json()["items"] == []
    assert other_api.post(f"/api/agent-keys/{view['id']}/revoke").status_code == 404


def test_two_owners_may_use_one_name(api, other_api, live_settings):
    first, first_key = make_key(api, live_settings)
    second, second_key = make_key(other_api, live_settings)
    assert first["item"] != second["item"] and first_key != second_key
    other_api.post(f"/api/agent-keys/{second['id']}/revoke")
    assert agent_client(live_settings, first_key).get("/api/trades").status_code == 200
    assert (live_settings.secrets_dir / first["item"].removeprefix("trading-journal-")).exists()
