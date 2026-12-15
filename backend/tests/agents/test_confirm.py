"""Task 6: the user confirms, replaces or rejects agent entries (API-P0-012)."""

from tests.agents.helpers import a_trade, named, offer


def _decide(api, entry, action, status=200, **body):
    response = api.post(f"/api/agent-entries/{entry['id']}/{action}", json=body or None)
    assert response.status_code == status, response.text
    return response.json()


def _tranche(api, trade):
    return api.get(f"/api/trades/{trade}").json()["tranches"][0]


def test_a_confirmed_stop_counts_with_the_agent_named(agent, api):
    trade = a_trade(api)
    entry = offer(agent, trade, "stop", {"price": "48"})
    assert _tranche(api, trade)["risk"] is None
    done = _decide(api, entry, "confirm")
    assert done["state"] == "confirmed" and done["decidedBy"] == "ann"
    tranche = _tranche(api, trade)
    assert tranche["originalStop"] == "48"
    assert tranche["stopConfirmed"] is True
    assert tranche["stops"][0]["author"] == "agent:desk"
    assert tranche["risk"] == "20.00"
    assert api.get(f"/api/trades/{trade}").json()["agentEntries"] == []


def test_a_confirmed_setup(agent, api):
    trade = a_trade(api)
    setup = named(api, "/api/setups")
    _decide(api, offer(agent, trade, "setup", {"setupId": setup}), "confirm")
    found = api.get(f"/api/trades/{trade}").json()["setup"]
    assert found["id"] == setup and found["author"] == "agent:desk" and found["confirmed"]


def test_a_setup_by_name_must_be_replaced(agent, api):
    trade = a_trade(api)
    entry = offer(agent, trade, "setup", {"text": "made-up pattern"})
    _decide(api, entry, "confirm", status=409)
    setup = named(api, "/api/setups")
    done = _decide(api, entry, "replace", value={"setupId": setup})
    assert done["state"] == "replaced"
    assert api.get(f"/api/trades/{trade}").json()["setup"]["author"] == "ann"


def test_review_fields(agent, api):
    trade = a_trade(api)
    reason = named(api, "/api/exit-reasons")
    tag = named(api, "/api/mistake-tags")
    for field, value in (
        ("exitReason", {"exitReasonId": reason}),
        ("mistakeTags", {"ids": [tag]}),
        ("lesson", {"text": "made-up lesson"}),
        ("notes", {"text": "made-up notes"}),
    ):
        _decide(api, offer(agent, trade, field, value), "confirm")
    detail = api.get(f"/api/trades/{trade}").json()
    assert detail["exitReasonId"] == reason
    assert detail["mistakeTagIds"] == [tag]
    assert (detail["lesson"], detail["notes"]) == ("made-up lesson", "made-up notes")


def test_replace_writes_the_users_value(agent, api):
    trade = a_trade(api)
    entry = offer(agent, trade, "stop", {"price": "48"})
    _decide(api, entry, "replace", value={"price": "47"})
    tranche = _tranche(api, trade)
    assert tranche["originalStop"] == "47" and tranche["stops"][0]["author"] == "ann"
    lesson = offer(agent, trade, "lesson", {"text": "x"})
    _decide(api, lesson, "replace", 422, value={"text": ""})


def test_reject_changes_nothing(agent, api):
    trade = a_trade(api)
    entry = offer(agent, trade, "lesson", {"text": "made-up"})
    assert _decide(api, entry, "reject")["state"] == "rejected"
    assert api.get(f"/api/trades/{trade}").json()["lesson"] == ""
    _decide(api, entry, "confirm", status=409)
    # the field is blank again, so another value can be offered
    offer(agent, trade, "lesson", {"text": "made-up again"})


def test_a_field_filled_meanwhile_goes_stale(agent, api):
    trade = a_trade(api)
    entry = offer(agent, trade, "lesson", {"text": "agent's"})
    api.patch(f"/api/trades/{trade}", json={"lesson": "mine"})
    answer = api.post(f"/api/agent-entries/{entry['id']}/confirm")
    assert answer.status_code == 409 and answer.json()["current"] == "mine"
    listed = api.get("/api/agent-entries?state=decided").json()["items"]
    assert listed[0]["state"] == "stale"
    assert api.get(f"/api/trades/{trade}").json()["lesson"] == "mine"


def test_a_sector(agent, api):
    entry = agent.post(
        "/api/rules/sectors/agent-entries", json={"symbol": "AAA", "sector": "Made-up"}
    ).json()
    _decide(api, entry, "confirm")
    assert api.post("/api/rules/sectors/agent-entries").status_code in (403, 422)
    sectors = {s["symbol"]: s["sector"] for s in api.get("/api/rules").json()["sectors"]}
    assert sectors.get("AAA") == "Made-up"


def test_list_and_count(agent, api):
    trade = a_trade(api)
    offer(agent, trade, "lesson", {"text": "x"})
    offer(agent, trade, "notes", {"text": "y"})
    listed = api.get("/api/agent-entries").json()
    assert listed["pending"] == 2
    assert [e["field"] for e in listed["items"]] == ["notes", "lesson"]  # newest first
    assert listed["items"][0]["trade"]["symbol"] == "AAA"
    assert api.get(f"/api/agent-entries?tradeId={trade}").json()["pending"] == 2


def test_agents_cannot_decide(agent, api):
    trade = a_trade(api)
    entry = offer(agent, trade, "lesson", {"text": "x"})
    for action in ("confirm", "reject"):
        assert agent.post(f"/api/agent-entries/{entry['id']}/{action}").status_code == 403
    assert agent.get("/api/agent-entries").status_code == 403


def test_another_owner_cannot_decide(agent, api, other_api):
    trade = a_trade(api)
    entry = offer(agent, trade, "lesson", {"text": "x"})
    assert other_api.post(f"/api/agent-entries/{entry['id']}/confirm").status_code == 404


def test_a_bad_sector_replacement_is_refused(agent, api):
    entry = agent.post(
        "/api/rules/sectors/agent-entries", json={"symbol": "AAA", "sector": "Made-up"}
    ).json()
    for value in ({"sector": "x" * 61}, {"foo": 1}, {"symbol": "!!"}):
        response = api.post(f"/api/agent-entries/{entry['id']}/replace", json={"value": value})
        assert response.status_code == 422, value


def test_an_entry_of_a_trade_that_goes_away_is_stale(agent, api):
    from tests.journal.helpers import add

    fill = add(api, "buy", 10, 50)
    trade = api.get("/api/trades").json()["items"][0]["id"]
    offer(agent, trade, "notes", {"text": "x"})
    api.post(f"/api/fills/{fill}/void", json={"reason": "made-up"})
    listed = api.get("/api/agent-entries").json()
    assert listed["pending"] == 0
    decided = api.get("/api/agent-entries?state=decided").json()["items"]
    assert decided[0]["state"] == "stale" and decided[0]["decidedBy"] == "app"


def test_a_confirmed_stop_is_checked_at_once(agent, api, db, ann):
    from datetime import UTC, datetime

    from sqlalchemy import select

    from app.rules.models import BreakRow, LimitSet
    from tests.rules.conftest import BLANK

    db.add(
        LimitSet(owner_id=ann.id, active="drawdown", drawdown=BLANK | {"stopDistance": "5"},
                 normal=BLANK, saved_at=datetime(2024, 1, 2, tzinfo=UTC))
    )  # fmt: skip
    db.commit()
    trade = a_trade(api)
    entry = offer(agent, trade, "stop", {"price": "40"})  # 20% away
    db.expire_all()
    assert not db.scalars(select(BreakRow).where(BreakRow.rule == "stopDistance")).all()
    _decide(api, entry, "replace", value={"price": "40"})
    db.expire_all()
    assert db.scalars(select(BreakRow).where(BreakRow.rule == "stopDistance")).all()
