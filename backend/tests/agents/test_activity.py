"""Phase 10dc Task 5: the agent activity log (API-P1-003, D10dc-3)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.agents.models import AgentAction
from tests.agents.conftest import agent_client, make_key
from tests.plans.helpers import PLAN


def log(db):
    db.expire_all()
    return list(db.scalars(select(AgentAction).order_by(AgentAction.seq)))


def shown(api, **params):
    response = api.get("/api/agent-activity", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_an_agents_write_is_logged_with_its_record(agent, db, value):
    response = agent.post("/api/plans", json=PLAN)
    assert response.status_code == 201, response.text
    [entry] = log(db)
    assert (entry.key_name, entry.method, entry.route, entry.status) == (
        "desk",
        "POST",
        "/api/plans",
        201,
    )
    assert entry.record_id == response.json()["id"]


def test_refused_writes_are_logged_too(agent, db, value):
    assert agent.post("/api/setups", json={"name": "made-up"}).status_code == 403
    assert agent.post("/api/plans", json={}).status_code == 422
    assert [(e.route, e.status, e.record_id) for e in log(db)] == [
        ("/api/setups", 403, None),
        ("/api/plans", 422, None),
    ]


def test_the_route_is_logged_never_the_filled_in_path_query_or_body(agent, db, value):
    plan = agent.post("/api/plans", json=PLAN).json()
    changed = agent.put(f"/api/plans/{plan['id']}?made=up", json=PLAN | {"entry": "51.75"})
    assert changed.status_code == 200, changed.text
    entry = log(db)[-1]
    assert entry.route == "/api/plans/{plan_id}"
    assert (entry.status, entry.record_id) == (200, plan["id"])
    stored = " ".join(str(getattr(entry, c.key)) for c in AgentAction.__table__.columns)
    assert "made=up" not in stored and "51.75" not in stored


def test_reads_and_the_traders_own_writes_are_not_logged(agent, api, db, value):
    assert agent.get("/api/plans").status_code == 200
    assert api.post("/api/plans", json=PLAN).status_code == 201
    assert log(db) == []


def test_a_key_that_is_not_known_is_not_logged(api, live_settings, db):
    stranger = agent_client(live_settings, "tj_" + "0" * 40)
    assert stranger.post("/api/plans", json=PLAN).status_code == 401
    assert log(db) == []


@pytest.mark.parametrize("where", ["_write", "_record_of"])
def test_a_logging_failure_leaves_the_answer_as_it_was(agent, db, value, monkeypatch, where):
    from app.agents import activity

    def broken(*args, **kwargs):
        raise RuntimeError("made-up failure")

    plan = agent.post("/api/plans", json=PLAN)
    monkeypatch.setattr(activity, where, broken)
    again = agent.post("/api/plans", json=PLAN | {"symbol": "bbb"})
    assert again.status_code == plan.status_code == 201
    assert set(again.json()) == set(plan.json()) and again.json()["symbol"] == "BBB"
    # the first is logged; the second only when the failure was in reading its record
    assert len(log(db)) == (2 if where == "_record_of" else 1)


def test_a_failed_key_lookup_leaves_the_answer_as_it_was(agent, db, monkeypatch):
    from app.agents import activity

    def broken(*args, **kwargs):
        raise RuntimeError("made-up failure")

    calls = []

    def broken_and_counted(*args, **kwargs):
        calls.append(1)
        broken()

    monkeypatch.setattr(activity, "_key_of", broken_and_counted)
    # a wrong method never reaches the key check: the log looks the key up itself
    answer = agent.delete("/api/plans")
    assert answer.status_code == 405 and answer.json() == {"detail": "Method Not Allowed"}
    assert calls == [1] and log(db) == []


def test_the_answer_keeps_its_headers(agent, api, value):
    seen = agent.post("/api/plans", json=PLAN)
    assert seen.headers["content-type"] == "application/json"
    assert seen.json()["id"]
    assert seen.headers["cache-control"] == "no-store"
    assert seen.headers["content-security-policy"]
    assert int(seen.headers["content-length"]) == len(seen.content)


def test_a_revoked_key_and_a_wrong_method_are_logged(agent, api, db, value):
    assert agent.delete("/api/plans").status_code == 405
    [key] = api.get("/api/agent-keys").json()["items"]
    assert api.post(f"/api/agent-keys/{key['id']}/revoke").status_code == 200
    assert agent.post("/api/plans", json=PLAN).status_code == 401
    assert [(e.method, e.status, e.key_name) for e in log(db)] == [
        ("DELETE", 405, "desk"),
        ("POST", 401, "desk"),
    ]


def test_a_body_that_cannot_be_read_and_a_web_page_are_logged(agent, db, value):
    bad = agent.post(
        "/api/plans", content=b"{not json", headers={"content-type": "application/json"}
    )
    assert bad.status_code == 422
    assert (
        agent.post("/api/plans", json=PLAN, headers={"origin": "http://made-up.test"}).status_code
        == 403
    )
    assert [e.status for e in log(db)] == [422, 403]


def test_only_a_record_id_is_kept_never_other_text():
    from app.agents.activity import _record_of

    assert _record_of(b'{"id": "not an id"}') is None
    assert _record_of(b'{"id": 5}') is None
    assert _record_of(b"[1]") is None
    made = "00000000-0000-4000-8000-000000000001"
    assert _record_of(f'{{"id": "{made}"}}'.encode()) == made


def test_entries_past_400_days_are_not_shown_before_the_next_write(api, db, ann):
    db.add(
        AgentAction(
            owner_id=ann.id,
            key_id=None,
            key_name="desk",
            method="POST",
            route="/api/plans",
            status=201,
            at=datetime.now(UTC) - timedelta(days=401),
        )  # fmt: skip
    )
    db.commit()
    assert shown(api)["items"] == []


def test_entries_older_than_400_days_are_removed(agent, db, ann, value):
    old = AgentAction(
        owner_id=ann.id, key_id=None, key_name="desk", method="POST", route="/api/plans",
        status=201, at=datetime.now(UTC) - timedelta(days=401),
    )  # fmt: skip
    kept = AgentAction(
        owner_id=ann.id, key_id=None, key_name="desk", method="POST", route="/api/plans",
        status=201, at=datetime.now(UTC) - timedelta(days=399),
    )  # fmt: skip
    db.add_all([old, kept])
    db.commit()
    assert agent.post("/api/plans", json=PLAN).status_code == 201
    assert [e.at.date() for e in log(db)][:1] == [kept.at.date()]
    assert len(log(db)) == 2


def test_the_trader_reads_it_newest_first_by_key(agent, api, live_settings, db, value):
    _, key = make_key(api, live_settings, name="other-desk")
    other = agent_client(live_settings, key)
    assert agent.post("/api/plans", json=PLAN).status_code == 201
    assert other.post("/api/setups", json={"name": "x"}).status_code == 403
    every = shown(api)
    assert [(i["key"], i["route"], i["status"]) for i in every["items"]] == [
        ("other-desk", "/api/setups", 403),
        ("desk", "/api/plans", 201),
    ]
    assert set(every["items"][0]) == {"at", "key", "method", "route", "status", "recordId"}
    assert every["next"] is None and every["keys"] == ["desk", "other-desk"]
    assert [i["key"] for i in shown(api, keyName="desk")["items"]] == ["desk"]


def test_fifty_a_page(api, db, ann):
    start = datetime.now(UTC) - timedelta(hours=1)
    db.add_all(
        AgentAction(
            owner_id=ann.id,
            key_id=None,
            key_name="desk",
            method="POST",
            route="/api/plans",
            status=201,
            at=start + timedelta(seconds=i),
        )  # fmt: skip
        for i in range(51)
    )
    db.commit()
    first = shown(api)
    assert len(first["items"]) == 50 and first["next"] == 2
    second = shown(api, page=2)
    assert len(second["items"]) == 1 and second["next"] is None
    assert api.get("/api/agent-activity", params={"page": 0}).status_code == 422


def test_closed_to_agents_and_to_other_owners(agent, other_api, db, value):
    assert agent.post("/api/plans", json=PLAN).status_code == 201
    assert agent.get("/api/agent-activity").status_code == 403
    assert shown(other_api)["items"] == []


@pytest.mark.parametrize("target", ["0017"])
def test_0018_down_and_up(engine, alembic_config, target):
    from alembic import command
    from sqlalchemy import inspect

    command.downgrade(alembic_config, target)
    assert "agent_actions" not in inspect(engine).get_table_names()
    command.upgrade(alembic_config, "head")
    assert "agent_actions" in inspect(engine).get_table_names()


def test_a_write_that_ends_in_an_error_is_logged_as_500(api, live_settings, db, value):
    from fastapi.testclient import TestClient

    from app.agents import permissions
    from app.main import create_app
    from tests.journal.conftest import ORIGIN

    _, key = make_key(api, live_settings)
    app = create_app(live_settings)

    @app.post("/api/made-up-failure")
    def fails():
        raise RuntimeError("made-up")

    sent = {"authorization": f"Bearer {key}"}
    client = TestClient(app, base_url=ORIGIN, headers=sent, raise_server_exceptions=False)
    permissions.AGENT_ROUTES.add(("POST", "/api/made-up-failure"))
    try:
        assert client.post("/api/made-up-failure").status_code == 500
    finally:
        permissions.AGENT_ROUTES.discard(("POST", "/api/made-up-failure"))
    assert [(e.route, e.status) for e in log(db)] == [("/api/made-up-failure", 500)]


def test_a_long_method_name_is_logged(agent, db):
    assert agent.request("PROPFIND", "/api/plans").status_code == 405
    assert [(e.method, e.status) for e in log(db)] == [("PROPFIND", 405)]


def test_keys_past_400_days_are_not_offered_in_the_filter(api, db, ann):
    db.add(
        AgentAction(
            owner_id=ann.id,
            key_id=None,
            key_name="gone",
            method="POST",
            route="/api/plans",
            status=201,
            at=datetime.now(UTC) - timedelta(days=401),
        )  # fmt: skip
    )
    db.commit()
    assert shown(api)["keys"] == []
