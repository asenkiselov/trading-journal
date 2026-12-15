"""Task 4: agents add plans and watchlist entries under their own name (D8ba-3, D8ba-6)."""

from tests.plans.helpers import PLAN, new_plan

ENTRY = {"symbol": "aaa", "direction": "long", "status": "WATCH", "entryDate": "2026-01-02"}


def test_an_agents_plan_waits_for_the_user(agent, api, value):
    made = new_plan(agent)
    assert made["author"] == "agent:desk"
    assert made["state"] == "awaiting_acceptance"
    assert made["current"]["author"] == "agent:desk"
    assert agent.post(f"/api/plans/{made['id']}/accept", json={"version": 1}).status_code == 403
    assert agent.post(f"/api/plans/{made['id']}/cancel").status_code == 403
    assert api.post(f"/api/plans/{made['id']}/accept", json={"version": 1}).status_code == 200


def test_an_agent_sets_no_times_or_author(agent, value):
    for field in ("identifiedAt", "acceptedAt", "author"):
        assert agent.post("/api/plans", json=PLAN | {field: "x"}).status_code == 422


def test_an_agent_changes_only_its_own_plans(agent, api, value):
    mine = new_plan(api)
    response = agent.put(f"/api/plans/{mine['id']}", json=PLAN | {"entry": "51"})
    assert response.status_code == 403
    assert len(api.get(f"/api/plans/{mine['id']}").json()["versions"]) == 1
    theirs = new_plan(agent)
    changed = agent.put(f"/api/plans/{theirs['id']}", json=PLAN | {"entry": "51"})
    assert changed.status_code == 200
    assert [v["author"] for v in changed.json()["versions"]] == ["agent:desk", "agent:desk"]


def test_an_unknown_setup_text_is_kept(agent, value):
    made = new_plan(agent, setupText="made-up pattern")
    assert made["current"]["setupText"] == "made-up pattern"
    assert made["current"]["setupId"] is None


def test_watchlist(agent, api):
    added = agent.post("/api/watchlist", json=ENTRY)
    assert added.status_code == 201
    entry = added.json()["id"]
    assert agent.patch(f"/api/watchlist/{entry}", json={"status": "NO"}).status_code == 200
    history = api.get(f"/api/watchlist/{entry}/history").json()
    assert {c["author"] for c in history} == {"agent:desk"}
    users = api.post("/api/watchlist", json=ENTRY).json()["id"]
    assert agent.patch(f"/api/watchlist/{users}", json={"status": "NO"}).status_code == 403
    assert api.get("/api/watchlist").json()[0]["status"] == "WATCH"


def test_an_accepted_or_edited_agent_plan_is_the_users(agent, api, value):
    accepted = new_plan(agent)
    api.post(f"/api/plans/{accepted['id']}/accept", json={"version": 1})
    response = agent.put(f"/api/plans/{accepted['id']}", json=PLAN | {"entry": "51"})
    assert response.status_code == 403
    edited = new_plan(agent)
    assert api.put(f"/api/plans/{edited['id']}", json=PLAN | {"entry": "51"}).status_code == 200
    assert agent.put(f"/api/plans/{edited['id']}", json=PLAN).status_code == 403


def test_a_watchlist_entry_the_user_changed_is_theirs(agent, api):
    entry = agent.post("/api/watchlist", json=ENTRY).json()["id"]
    api.patch(f"/api/watchlist/{entry}", json={"status": "NOT YET"})
    assert agent.patch(f"/api/watchlist/{entry}", json={"status": "NO"}).status_code == 403


def test_accepting_names_the_version_seen(agent, api, value):
    made = new_plan(agent)
    agent.put(f"/api/plans/{made['id']}", json=PLAN | {"stop": "30"})
    stale = api.post(f"/api/plans/{made['id']}/accept", json={"version": 1})
    assert stale.status_code == 409
    assert api.post(f"/api/plans/{made['id']}/accept", json={"version": 2}).status_code == 200


def test_one_agent_cannot_change_another_agents_work(agent, api, value, live_settings):
    from tests.agents.conftest import agent_client, make_key

    _, other_key = make_key(api, live_settings, "other")
    other = agent_client(live_settings, other_key)
    plan = new_plan(agent)
    assert other.put(f"/api/plans/{plan['id']}", json=PLAN).status_code == 403
    entry = agent.post("/api/watchlist", json=ENTRY).json()["id"]
    assert other.patch(f"/api/watchlist/{entry}", json={"status": "NO"}).status_code == 403
