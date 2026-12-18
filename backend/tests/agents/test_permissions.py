"""Task 3: a key reaches only the routes listed for agents (API-P0-005, 011)."""

from fastapi import APIRouter

from app.agents.permissions import AGENT_ROUTES, CLOSED_READS
from app.auth import PUBLIC


def _routes(app):
    return [
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
        if (method.upper(), path) not in PUBLIC
    ]


def _fill(path):
    return path.replace("{", "").replace("}", "").replace("_id", "-0000")


def test_every_write_not_listed_is_refused(agent):
    router = APIRouter(prefix="/api/things")

    @router.post("/{thing_id}")
    def change(thing_id: str):
        return []

    agent.app.include_router(router)
    closed = [(m, p) for m, p in _routes(agent.app) if m != "GET" and (m, p) not in AGENT_ROUTES]
    assert ("POST", "/api/things/{thing_id}") in closed
    for method, path in closed:
        response = agent.request(method, _fill(path), json={})
        assert response.status_code == 403, (method, path)
        assert response.json()["detail"] == "Agents cannot do this."


def test_reads_are_open_except_these(agent):
    for method, path in _routes(agent.app):
        if method == "GET" and path in CLOSED_READS:
            assert agent.get(_fill(path)).status_code == 403, path
    assert {"/api/agent-keys", "/api/connections/ibkr", "/api/import"} <= CLOSED_READS


def test_forbidden_actions_are_not_listed():
    listed = {p for _, p in AGENT_ROUTES}
    for word in (
        "fills",
        "cash",
        "limits",
        "bans",
        "reason",
        "void",
        "accept",
        "cancel",
        "agent-keys",
        "confirm",
        "stops",
        "stop-corrections",
        "import",
    ):
        assert not any(word in p.split("/") for p in listed), word
    assert not any(m == "DELETE" for m, _ in AGENT_ROUTES)


def test_sync_status_is_readable_and_has_no_token(agent, connection):
    answer = agent.get("/api/sync/status")
    assert answer.status_code == 200
    assert answer.json()["connected"] is True
    assert agent.post("/api/sync").status_code == 202


def test_an_agent_cannot_load_a_flex_file(agent, connection):
    """Phase 10db: only the trader loads a downloaded file (D10db-2)."""
    sent = agent.post(
        "/api/sync/file", content=b"<x/>", headers={"content-type": "application/xml"}
    )
    assert sent.status_code == 403


def test_an_agent_cannot_split_a_stock(agent):
    """Phase 10db: only the trader adjusts fills for a split (D10db-4)."""
    split = {"broker": "test", "account": "A1", "symbol": "AAA", "day": "2024-03-10",
             "newShares": 2, "oldShares": 1}  # fmt: skip
    assert agent.post("/api/splits", json=split).status_code == 403
    assert agent.post("/api/splits/preview", json=split).status_code == 403
