"""Spec 7 properties 1 to 4, over every route, with random bodies (Hypothesis)."""

import json
import uuid

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import text

from app.agents.permissions import AGENT_ROUTES
from app.auth import PUBLIC
from tests.agents.conftest import agent_client, make_key
from tests.agents.helpers import a_trade, named
from tests.plans.helpers import PLAN

# what an agent request may never change (property 2), and the user's own fields (property 3)
PROTECTED = {
    "fills": "select id, symbol, side, quantity, price, executed_at, cancelled_at from fills",
    "fill_adjustments": "select * from fill_adjustments",
    "manual_cash": "select * from manual_cash",
    "limit_sets": "select * from limit_sets",
    "ticker_bans": "select * from ticker_bans",
    "ticker_sectors": "select * from ticker_sectors",
    "break_reasons": "select id, reason, explained_at from breaks",
    "trades": "select id, setup_id, setup_confirmed, notes, exit_reason_id, lesson, voided_at, "
    "no_plan from trades",
    "stop_events": "select * from stop_events",
    "trade_mistake_tags": "select * from trade_mistake_tags",
    "setups": "select * from setups",
    "agent_keys": "select id, revoked_at, key_hash from agent_keys",
    # agents add plans; they never touch the user's, or accept or cancel any
    "users_plans": "select id, accepted_at, cancelled_at, trade_id from plans "
    "where author not like 'agent:%'",
    "plan_decisions": "select id from plans "
    "where accepted_at is not null or cancelled_at is not null",
}
# a request without a valid key changes nothing at all (property 1)
EVERYTHING = PROTECTED | {
    "plan_versions": "select id from plan_versions",
    "watchlist": "select id, status from watchlist_entries",
    "agent_entries": "select id, decision from agent_entries",
}


PARAMETERS = (
    "trade_id", "tranche_id", "plan_id", "entry_id", "fill_id", "item_id", "ban_id", "break_id",
    "setup_id", "key_id", "row_id", "attachment_id",
)  # fmt: skip


def snapshot(db, queries):
    db.rollback()
    found = {}
    for name, query in queries.items():
        rows = db.execute(text(query)).mappings().all()
        found[name] = sorted(json.dumps(dict(r), default=str, sort_keys=True) for r in rows)
    return found


def routes(app):
    return [
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
        if (method.upper(), path) not in PUBLIC
    ]


bodies = st.recursive(
    st.none() | st.booleans() | st.integers(-5, 5) | st.sampled_from(["", "48", "x", "AAA"]),
    lambda inner: (
        st.lists(inner, max_size=3)
        | st.dictionaries(
            st.sampled_from(
                [
                    "field",
                    "value",
                    "price",
                    "text",
                    "symbol",
                    "sector",
                    "status",
                    "setupId",
                    "reason",
                    "name",
                    "entry",
                    "stop",
                    "direction",
                ]
            ),
            inner,
            max_size=4,
        )
    ),  # fmt: skip
    max_leaves=8,
)


WATCH = {"symbol": "aaa", "direction": "long", "status": "WATCH", "entryDate": "2026-01-02"}


def _world(api, live_settings, db):
    """A trade with the user's own stop and lesson, a second one left blank, a setup, a ban,
    and plans and watchlist entries made by an agent and by the user."""
    trade = a_trade(api)
    tranche = api.get(f"/api/trades/{trade}").json()["tranches"][0]["id"]
    api.post(f"/api/tranches/{tranche}/stops", json={"price": "47"})
    api.patch(f"/api/trades/{trade}", json={"lesson": "the user's own"})
    blank = a_trade(api, symbol="CCC")
    setup = named(api, "/api/setups")
    api.post("/api/rules/bans", json={"symbol": "BBB", "reason": "made-up", "start": "2024-01-02"})
    _, key = make_key(api, live_settings)
    agent = agent_client(live_settings, key)
    agents_plan = agent.post("/api/plans", json=PLAN).json()["id"]
    users_plan = api.post("/api/plans", json=PLAN).json()["id"]
    agents_entry = agent.post("/api/watchlist", json=WATCH).json()["id"]
    users_entry = api.post("/api/watchlist", json=WATCH).json()["id"]
    return {
        "key": key,
        "trade_id": [trade, blank],
        "tranche_id": [tranche],
        "plan_id": [agents_plan, users_plan],
        "entry_id": [agents_entry, users_entry],
        "setup_id": [setup],
    }


def _body(data, method, path, ids):
    """Mostly well-formed bodies for the routes agents may write to, so they get past checks."""
    if path.endswith("/agent-entries") and "sectors" not in path:
        field = data.draw(st.sampled_from(["setup", "stop", "exitReason", "mistakeTags",
                                           "lesson", "notes"]))  # fmt: skip
        value = {
            "setup": {"setupId": ids["setup_id"][0]},
            "stop": {"price": data.draw(st.sampled_from(["40", "48", "49.5", "51"]))},
            "exitReason": {"exitReasonId": str(uuid.UUID(int=1))},
            "mistakeTags": {"ids": [str(uuid.UUID(int=2))]},
        }.get(field, {"text": "made-up"})
        return {"field": field, "value": value}
    if path.endswith("sectors/agent-entries"):
        return {"symbol": data.draw(st.sampled_from(["AAA", "BBB"])), "sector": "Made-up"}
    if path.startswith("/api/plans") and method in ("POST", "PUT") and "size" not in path:
        return PLAN | {"entry": data.draw(st.sampled_from(["50", "52"]))}
    if path.startswith("/api/watchlist"):
        return WATCH | {"status": data.draw(st.sampled_from(["WATCH", "NOT YET", "NO"]))}
    return data.draw(bodies)


@settings(max_examples=80, deadline=None, suppress_health_check=list(HealthCheck))
@given(data=st.data())
def test_agents_never_change_records_or_rules(api, live_settings, db, value, data):
    # the fixtures last for the whole test, so the world and key are made once
    ids = getattr(api, "_world", None) or _world(api, live_settings, db)
    api._world = ids
    # one client for the whole test: each one opens its own database connections
    agent = ids.get("agent") or agent_client(live_settings, ids["key"])
    ids["agent"] = agent
    allowed = sorted(AGENT_ROUTES)
    versions = {"v": f"select id from plan_versions where plan_id = '{ids['plan_id'][1]}'"}
    before = snapshot(db, PROTECTED)
    users_plan = snapshot(db, versions)
    for _ in range(data.draw(st.integers(1, 4))):
        # half the time a route agents may write to, so its own checks are exercised
        pool = allowed if data.draw(st.booleans()) else routes(agent.app)
        method, path = data.draw(st.sampled_from(pool))
        for name in PARAMETERS:
            if "{" + name + "}" in path:
                choices = ids.get(name) or [str(uuid.UUID(int=data.draw(st.integers(0, 3))))]
                path = path.replace("{" + name + "}", data.draw(st.sampled_from(choices)))
        agent.request(method, path, json=_body(data, method, path, ids))
    assert snapshot(db, PROTECTED) == before
    # property 3: the user's own plan gets no agent version
    assert snapshot(db, versions) == users_plan


@settings(max_examples=40, deadline=None, suppress_health_check=list(HealthCheck))
@given(data=st.data())
def test_without_a_valid_key_nothing_changes(api, live_settings, db, value, data):
    if not getattr(api, "_world", None):
        api._world = _world(api, live_settings, db)
    before = snapshot(db, EVERYTHING)
    header = data.draw(st.sampled_from(["Bearer tj_" + "a" * 43, "Bearer tj_", "Basic x", "x"]))
    clients = api._world.setdefault("strangers", {})
    stranger = clients.get(header) or agent_client(live_settings, "unused", authorization=header)
    clients[header] = stranger
    method, path = data.draw(st.sampled_from(routes(stranger.app)))
    path = path.replace("{", "").replace("}", "")
    response = stranger.request(method, path, json=data.draw(bodies))
    assert response.status_code in (400, 401, 403, 404, 405, 422)
    assert snapshot(db, EVERYTHING) == before
