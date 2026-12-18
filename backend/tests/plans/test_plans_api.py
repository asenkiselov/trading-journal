"""PLAN-P0-002 to 006, 008, 010, 012 through the API. All tickers and figures are made up."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.models import now
from app.plans.models import Plan, PlanVersion
from tests.journal.helpers import add
from tests.plans.helpers import PLAN, new_plan, value_of
from tests.rules.conftest import BLANK


def test_signed_out_gets_nothing(client):
    assert client.get("/api/plans").status_code == 401
    assert client.post("/api/plans", json=PLAN).status_code == 401
    assert client.post("/api/plans/size", json=PLAN).status_code == 401


def test_a_plan_is_sized_from_the_limits_and_the_account_value(api, value, save):
    save(drawdown={"riskPerTrade": "1"})
    made = new_plan(api)
    current = made["current"]
    # 10000 x 1% / 2 = 50 shares
    assert current["shares"] == 50
    assert current["risk"] == "100"
    assert current["position"] == "2500"
    assert current["target2r"] == "54" and current["target3r"] == "56"
    assert current["accountValue"] == "10000" and current["riskLimit"] == "1"
    assert current["sizeReason"] is None
    assert made["symbol"] == "AAA" and made["state"] == "open"
    assert made["identifiedAt"] and made["readyAt"] and made["expiresAt"]
    assert made["author"] == "ann" and made["byAgent"] is False


def test_the_app_sets_the_time_and_the_size(api, value, save):
    for field, sent in (("identifiedAt", "2024-01-01T00:00:00Z"), ("shares", 5), ("risk", "1")):
        response = api.post("/api/plans", json=PLAN | {field: sent})
        assert response.status_code == 422, field
    assert api.get("/api/plans").json() == []


def test_a_stop_on_the_wrong_side_is_refused_and_nothing_is_saved(api):
    response = api.post("/api/plans", json=PLAN | {"stop": "51"})
    assert response.status_code == 422
    assert "stop" in response.text
    assert api.get("/api/plans").json() == []
    short = api.post("/api/plans", json=PLAN | {"direction": "short", "stop": "49"})
    assert short.status_code == 422


def test_zero_shares_are_saved_with_the_reason(api, value, save):
    save(drawdown={"riskPerTrade": "0.01"})
    made = new_plan(api, stop="10")
    assert made["current"]["shares"] == 0
    assert made["current"]["sizeReason"] == "the stop is too wide for the risk budget"


def test_without_an_account_value_the_plan_is_saved_without_a_size(api, save):
    save(drawdown={"riskPerTrade": "1"})
    made = new_plan(api)
    assert made["current"]["shares"] is None
    assert made["current"]["sizeReason"] == "cannot evaluate: no account value"


def test_the_only_account_is_used_when_none_is_sent(api, db, ann):
    value_of(db, ann, account="U9", broker="ibkr")
    body = {k: v for k, v in PLAN.items() if k not in ("broker", "account")}
    made = api.post("/api/plans", json=body)
    assert made.status_code == 201, made.text
    assert (made.json()["broker"], made.json()["account"]) == ("ibkr", "U9")


def test_with_several_accounts_one_must_be_chosen(api, db, ann):
    value_of(db, ann, account="U9", broker="ibkr")
    value_of(db, ann, account="U8", broker="ibkr")
    body = {k: v for k, v in PLAN.items() if k not in ("broker", "account")}
    response = api.post("/api/plans", json=body)
    assert response.status_code == 422
    assert "account" in response.text


def test_a_banned_ticker_is_saved_and_shown(api, value, save):
    save(drawdown={"riskPerTrade": "1"})
    today = datetime.now(UTC).date()
    ban = {
        "symbol": "AAA",
        "fromDate": str(today),
        "untilDate": str(today + timedelta(days=9)),
        "reason": "made-up reason",
    }
    assert api.post("/api/rules/bans", json=ban).status_code == 201
    made = new_plan(api)
    assert made["ban"]["untilDate"] == ban["untilDate"]
    preview = {item["rule"]: item for item in made["preview"]}
    assert preview["bannedTicker"]["status"] == "break"


def test_the_preview_counts_what_is_used_today(api, value, save):
    save(drawdown={"openPositions": "1", "riskPerTrade": "1"})
    at = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    add(api, "buy", 10, 20, symbol="BBB", executedAt=at)
    preview = {i["rule"]: i for i in new_plan(api)["preview"]}
    assert preview["openPositions"]["status"] == "break"
    assert preview["openPositions"]["actual"] == "2"
    save(drawdown={"openPositions": "2", "riskPerTrade": "1"})
    preview = {i["rule"]: i for i in new_plan(api)["preview"]}
    assert preview["openPositions"]["status"] == "ok"


def test_the_preview_judges_the_plan_itself(api, value, save):
    save(drawdown={"riskPerTrade": "1", "stopDistance": "3", "totalOpenRisk": "0.5"})
    preview = {i["rule"]: i for i in new_plan(api)["preview"]}
    # 2 / 50 = 4% > 3%; risk 100 = 1% of 10000 > 0.5%
    assert preview["stopDistance"]["status"] == "break"
    assert preview["riskPerTrade"]["status"] == "ok"
    assert preview["totalOpenRisk"]["status"] == "break"


def test_sizing_without_saving(api, value, save):
    save(drawdown={"riskPerTrade": "1"})
    found = api.post("/api/plans/size", json=PLAN)
    assert found.status_code == 200, found.text
    assert found.json()["shares"] == 50
    assert {i["rule"] for i in found.json()["preview"]} >= {"riskPerTrade", "openPositions"}
    assert api.get("/api/plans").json() == []
    assert api.post("/api/plans/size", json=PLAN | {"stop": "60"}).status_code == 422


def test_changes_before_entry_add_versions(api, value, save):
    save(drawdown={"riskPerTrade": "1"})
    made = new_plan(api)
    changed = api.put(f"/api/plans/{made['id']}", json=PLAN | {"stop": "45"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["current"]["stop"] == "45"
    assert changed.json()["identifiedAt"] == made["identifiedAt"]
    found = api.get(f"/api/plans/{made['id']}").json()
    assert [v["number"] for v in found["versions"]] == [2, 1]
    assert found["versions"][1]["stop"] == "48"
    # the ticker and direction are what the plan is; they cannot change
    other = api.put(f"/api/plans/{made['id']}", json=PLAN | {"symbol": "BBB"})
    assert other.status_code == 422


def test_a_linked_plan_is_frozen(api, db, value):
    made = new_plan(api)
    db.execute(update(Plan).values(ever_linked=True))
    db.commit()
    response = api.put(f"/api/plans/{made['id']}", json=PLAN | {"stop": "45"})
    assert response.status_code == 409
    assert len(db.scalars(select(PlanVersion)).all()) == 1
    assert api.get(f"/api/plans/{made['id']}").json()["frozen"] is True


def test_cancel(api, value):
    made = new_plan(api)
    response = api.post(f"/api/plans/{made['id']}/cancel")
    assert response.status_code == 200
    assert response.json()["state"] == "cancelled"
    assert api.put(f"/api/plans/{made['id']}", json=PLAN).status_code == 409
    assert api.post(f"/api/plans/{made['id']}/cancel").status_code == 409


def test_an_unused_plan_expires_after_ten_trading_days(api, db, value):
    made = new_plan(api)
    db.execute(update(Plan).values(identified_at=now() - timedelta(days=20)))
    db.commit()
    assert api.get(f"/api/plans/{made['id']}").json()["state"] == "expired"
    assert api.get("/api/plans?state=expired").json()[0]["id"] == made["id"]
    assert api.get("/api/plans?state=open").json() == []
    assert api.put(f"/api/plans/{made['id']}", json=PLAN).status_code == 409


def test_an_agent_plan_waits_for_acceptance(api, db, ann, value):
    made = new_plan(api)
    db.execute(update(Plan).values(author="agent:desk"))
    db.commit()
    found = api.get(f"/api/plans/{made['id']}").json()
    assert found["state"] == "awaiting_acceptance" and found["byAgent"] is True
    accepted = api.post(f"/api/plans/{made['id']}/accept", json={"version": 1})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["state"] == "open" and accepted.json()["acceptedAt"]
    assert api.post(f"/api/plans/{made['id']}/accept", json={"version": 1}).status_code == 409


def test_a_hand_plan_needs_no_acceptance(api, value):
    made = new_plan(api)
    assert api.post(f"/api/plans/{made['id']}/accept", json={"version": 1}).status_code == 409


def test_another_owner_sees_nothing(api, other_api, value):
    made = new_plan(api)
    assert other_api.get("/api/plans").json() == []
    assert other_api.get(f"/api/plans/{made['id']}").status_code == 404
    assert other_api.put(f"/api/plans/{made['id']}", json=PLAN).status_code == 404
    assert other_api.post(f"/api/plans/{made['id']}/cancel").status_code == 404


def test_every_field_can_be_typed_by_hand(api, value):
    setup = api.post("/api/setups", json={"name": "Made-up setup"}).json()
    made = new_plan(api, setupId=setup["id"], verdict="FAIL")
    assert made["current"]["setupId"] == setup["id"]
    assert made["current"]["verdict"] == "FAIL"
    assert made["current"]["conditions"] == "made-up condition"
    assert made["current"]["analysisNote"] == "made-up note"


def test_a_setup_of_another_owner_is_refused(api, other_api, value):
    theirs = other_api.post("/api/setups", json={"name": "Made-up setup"}).json()
    response = api.post("/api/plans", json=PLAN | {"setupId": theirs["id"]})
    assert response.status_code == 422
    assert "setup" in response.text


def test_blank_limits_give_no_size(api, value, save):
    save(drawdown=BLANK)
    assert new_plan(api)["current"]["sizeReason"] == "no limits"


def test_a_setup_used_by_a_plan_cannot_be_deleted(api, value):
    setup = api.post("/api/setups", json={"name": "Made-up setup"}).json()
    new_plan(api, setupId=setup["id"])
    response = api.delete(f"/api/setups/{setup['id']}")
    assert response.status_code == 409
    assert "plan" in response.text


# Phase 10da Task 6: the ready list (PLAN-P1-002; D10da-6)


def saved_ago(api, db, age, **over):
    made = new_plan(api, **over)
    db.execute(update(Plan).where(Plan.id == made["id"]).values(identified_at=now() - age))
    db.commit()
    return made["id"]


def test_ready_once_the_24_hours_have_passed(api, db, value):
    waiting = saved_ago(api, db, timedelta(hours=23, minutes=59))
    newer = saved_ago(api, db, timedelta(hours=24, seconds=5))
    older = saved_ago(api, db, timedelta(hours=30))
    ready = api.get("/api/plans", params={"ready": "true"}).json()
    assert [p["id"] for p in ready] == [older, newer]  # oldest ready first
    every = {p["id"]: p["ready"] for p in api.get("/api/plans").json()}
    assert every == {waiting: False, newer: True, older: True}


def test_never_ready_unless_open(api, db, ann, value):
    cancelled = saved_ago(api, db, timedelta(hours=30))
    assert api.post(f"/api/plans/{cancelled}/cancel").status_code == 200
    expired = saved_ago(api, db, timedelta(days=30))
    awaiting = saved_ago(api, db, timedelta(hours=30), symbol="bbb")
    db.execute(update(Plan).where(Plan.id == awaiting).values(author="agent:desk"))
    linked = saved_ago(api, db, timedelta(hours=30), symbol="ccc")
    db.commit()
    add(api, "buy", 10, 50, symbol="CCC", executedAt=now().isoformat())
    states = {p["id"]: (p["state"], p["ready"]) for p in api.get("/api/plans").json()}
    assert states == {
        cancelled: ("cancelled", False),
        expired: ("expired", False),
        awaiting: ("awaiting_acceptance", False),
        linked: ("linked", False),
    }
    assert api.get("/api/plans", params={"ready": "true"}).json() == []
