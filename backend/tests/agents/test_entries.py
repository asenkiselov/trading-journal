"""Task 5: agents offer values for blank fields; the record does not change (API-P0-010)."""

import pytest
from sqlalchemy import func, select

from app.agents.models import AgentEntry
from app.journal.models import StopEvent
from app.rules.models import TickerSector
from tests.agents.helpers import a_trade, named, offer


def _snapshot(api, trade):
    detail = api.get(f"/api/trades/{trade}").json()
    detail.pop("agentEntries", None)
    return detail, api.get("/api/rules/checks").json()


def test_each_blank_field_takes_an_offer(agent, api, db):
    trade = a_trade(api)
    before = _snapshot(api, trade)
    values = {
        "setup": {"setupId": named(api, "/api/setups")},
        "stop": {"price": "48"},
        "exitReason": {"exitReasonId": named(api, "/api/exit-reasons")},
        "mistakeTags": {"ids": [named(api, "/api/mistake-tags")]},
        "lesson": {"text": "made-up lesson"},
        "notes": {"text": "made-up notes"},
    }
    before = _snapshot(api, trade)
    for field, value in values.items():
        made = offer(agent, trade, field, value)
        assert made["author"] == "agent:desk"
        assert made["state"] == "pending"
    # nothing on the trade, its stops or its checks changed
    assert _snapshot(api, trade) == before
    assert db.scalar(select(func.count()).select_from(StopEvent)) == 0
    listed = api.get(f"/api/trades/{trade}").json()["agentEntries"]
    assert {e["field"] for e in listed} == set(values)


def test_a_field_that_is_filled_is_refused_with_its_value(agent, api):
    trade = a_trade(api)
    api.patch(f"/api/trades/{trade}", json={"lesson": "the user's own"})
    response = agent.post(
        f"/api/trades/{trade}/agent-entries", json={"field": "lesson", "value": {"text": "x"}}
    )
    assert response.status_code == 409
    assert response.json()["current"] == "the user's own"


def test_a_field_already_offered_is_refused(agent, api):
    trade = a_trade(api)
    offer(agent, trade, "notes", {"text": "first"})
    answer = offer(agent, trade, "notes", {"text": "second"}, status=409)
    assert answer["pending"]["value"] == {"text": "first"}


def test_a_stop_needs_the_right_side_and_no_original(agent, api):
    trade = a_trade(api)
    offer(agent, trade, "stop", {"price": "51"}, status=422)
    detail = api.get(f"/api/trades/{trade}").json()
    tranche = detail["tranches"][0]["id"]
    api.post(f"/api/tranches/{tranche}/stops", json={"price": "47"})
    answer = offer(agent, trade, "stop", {"price": "48"}, status=409)
    assert answer["current"] == "47"


@pytest.mark.parametrize(
    ("field", "value", "status"),
    [
        ("setup", {"setupId": "00000000-0000-0000-0000-000000000000"}, 404),
        ("setup", {}, 422),
        ("mistakeTags", {"ids": []}, 422),
        ("stop", {"price": "-1"}, 422),
        ("lesson", {"text": ""}, 422),
        ("unknown", {"text": "x"}, 422),
        ("lesson", {"text": "x", "more": 1}, 422),
    ],
)
def test_bad_offers(agent, api, field, value, status):
    trade = a_trade(api)
    offer(agent, trade, field, value, status=status)


def test_a_setup_by_name_is_kept_for_mapping(agent, api):
    trade = a_trade(api)
    made = offer(agent, trade, "setup", {"text": "made-up pattern"})
    assert made["value"] == {"text": "made-up pattern"}


def test_another_owners_trade_looks_missing(agent, other_api):
    trade = a_trade(other_api)
    offer(agent, trade, "notes", {"text": "x"}, status=404)


def test_a_voided_trade_is_refused(agent, api):
    trade = a_trade(api)
    api.post(f"/api/trades/{trade}/void", json={"reason": "made-up"})
    offer(agent, trade, "notes", {"text": "x"}, status=409)


def test_the_user_does_not_offer(api):
    trade = a_trade(api)
    offer(api, trade, "notes", {"text": "x"}, status=403)


def test_sectors(agent, api, db):
    path = "/api/rules/sectors/agent-entries"
    made = agent.post(path, json={"symbol": "aaa", "sector": "Made-up sector"})
    assert made.status_code == 201
    assert made.json()["symbol"] == "AAA"
    assert db.scalars(select(TickerSector)).all() == []
    assert agent.post(path, json={"symbol": "AAA", "sector": "Other"}).status_code == 409
    api.put("/api/rules/sectors", json={"symbol": "BBB", "sector": "Mine"})
    taken = agent.post(path, json={"symbol": "bbb", "sector": "Other"})
    assert taken.status_code == 409 and taken.json()["current"] == "Mine"
    assert db.scalar(select(func.count()).select_from(AgentEntry)) == 1
