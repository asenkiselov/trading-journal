"""PLAN-P0-007, 011, 012: plans linked to trades. All tickers and figures are made up."""

from datetime import timedelta

from sqlalchemy import select, update

from app.models import now
from app.plans.models import Plan, PlanVersion
from tests.journal.helpers import add, detail, trades
from tests.plans.helpers import PLAN, new_plan


def plan_at(api, db, days_ago, **over):
    """A plan as if it had been saved that many days ago."""
    made = new_plan(api, **over)
    then = now() - timedelta(days=days_ago)
    db.execute(update(Plan).where(Plan.id == made["id"]).values(identified_at=then))
    db.execute(update(PlanVersion).where(PlanVersion.plan_id == made["id"]).values(created_at=then))
    db.commit()
    return made["id"]


def fill_at(api, days_ago, side="buy", quantity=10, price=50, **more):
    at = (now() - timedelta(days=days_ago)).isoformat()
    return add(api, side, quantity, price, executedAt=at, **more)


def linked(api, trade_id):
    response = api.get(f"/api/trades/{trade_id}/plan")
    assert response.status_code == 200, response.text
    return response.json()


def only_trade(api, **params):
    found = trades(api, **params)
    assert len(found) == 1, found
    return found[0]["id"]


def stored(db, plan_id):
    db.expire_all()
    return db.get(Plan, plan_id)


def test_a_new_trade_gets_the_newest_earlier_plan(api, db, value):
    plan_at(api, db, 3)
    newer = plan_at(api, db, 2)
    fill_at(api, 1)
    trade = only_trade(api)
    found = linked(api, trade)
    assert found["plan"]["id"] == newer
    assert found["plan"]["linkKind"] == "auto"
    assert stored(db, newer).ever_linked
    assert api.get(f"/api/plans/{newer}").json()["state"] == "linked"


def test_a_plan_saved_after_the_first_fill_does_not_cover_it(api, db, value):
    fill_at(api, 1)
    new_plan(api)
    assert linked(api, only_trade(api))["plan"] is None


def test_only_the_same_ticker_direction_and_account(api, db, value):
    plan_at(api, db, 3, symbol="BBB")
    plan_at(api, db, 3, direction="short", stop="52")
    plan_at(api, db, 3, account="A2")
    fill_at(api, 1)
    assert linked(api, only_trade(api))["plan"] is None


def test_cancelled_and_expired_plans_are_never_linked(api, db, value):
    cancelled = plan_at(api, db, 2)
    api.post(f"/api/plans/{cancelled}/cancel")
    plan_at(api, db, 40)
    fill_at(api, 1)
    trade = only_trade(api)
    assert linked(api, trade)["plan"] is None
    assert api.put(f"/api/trades/{trade}/plan", json={"planId": cancelled}).status_code == 409


def test_an_agent_plan_counts_only_if_accepted_before_the_first_fill(api, db, value):
    agent = plan_at(api, db, 3)
    db.execute(update(Plan).values(author="agent:desk"))
    db.commit()
    fill_at(api, 1)
    trade = only_trade(api)
    assert linked(api, trade)["plan"] is None
    # accepted now, after the fill: still not
    api.post(f"/api/plans/{agent}/accept", json={"version": 1})
    assert linked(api, trade)["plan"] is None
    db.execute(update(Plan).values(accepted_at=now() - timedelta(days=2)))
    db.commit()
    fill_at(api, 1, symbol="CCC")  # any change links again
    assert linked(api, trade)["plan"]["id"] == agent


def test_a_plan_covers_one_trade(api, db, value):
    only = plan_at(api, db, 5)
    fill_at(api, 4)
    fill_at(api, 3.5, side="sell")
    fill_at(api, 3)
    found = trades(api)
    assert len(found) == 2
    links = [linked(api, t["id"])["plan"] for t in found]
    assert [p and p["id"] for p in links].count(only) == 1
    assert links.count(None) == 1


def test_choose_an_earlier_plan_or_none(api, db, value):
    older = plan_at(api, db, 3)
    newer = plan_at(api, db, 2)
    fill_at(api, 1)
    trade = only_trade(api)
    chosen = api.put(f"/api/trades/{trade}/plan", json={"planId": older})
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["plan"]["id"] == older
    assert chosen.json()["plan"]["linkKind"] == "user"
    assert stored(db, newer).trade_id is None
    later = new_plan(api)["id"]
    assert api.put(f"/api/trades/{trade}/plan", json={"planId": later}).status_code == 409
    other = plan_at(api, db, 2, symbol="BBB")
    assert api.put(f"/api/trades/{trade}/plan", json={"planId": other}).status_code == 409
    none = api.put(f"/api/trades/{trade}/plan", json={"planId": None})
    assert none.json()["plan"] is None
    fill_at(api, 1, symbol="CCC")  # any change runs the linking again
    assert linked(api, trade)["plan"] is None
    # the user's choice is offered back
    assert {p["id"] for p in linked(api, trade)["choices"]} == {older, newer}


def test_an_earlier_fill_that_comes_later_undoes_a_link(api, db, value):
    plan = plan_at(api, db, 2)
    fill_at(api, 1)
    trade = only_trade(api)
    assert linked(api, trade)["plan"]["id"] == plan
    fill_at(api, 3)  # the trade now opened before the plan
    trade = only_trade(api)
    assert linked(api, trade)["plan"] is None
    assert stored(db, plan).trade_id is None


def test_a_users_link_undone_is_recorded(api, db, value):
    older = plan_at(api, db, 3)
    plan_at(api, db, 2)
    fill_at(api, 1)
    trade = only_trade(api)
    api.put(f"/api/trades/{trade}/plan", json={"planId": older})
    fill_at(api, 4)
    trade = only_trade(api)
    assert linked(api, trade)["plan"] is None
    assert older in detail(api, trade)["conflict"]["plan"]


def test_a_voided_trade_lets_its_plan_go(api, db, value):
    plan = plan_at(api, db, 2)
    fill_at(api, 1)
    trade = only_trade(api)
    response = api.post(f"/api/trades/{trade}/void", json={"reason": "made-up reason"})
    assert response.status_code == 200, response.text
    assert stored(db, plan).trade_id is None
    assert stored(db, plan).ever_linked


def test_the_plan_suggests_a_setup_and_a_stop_to_confirm(api, db, value):
    setup = api.post("/api/setups", json={"name": "Made-up setup"}).json()
    plan_at(api, db, 2, setupId=setup["id"], stop="47")
    fill_at(api, 1)
    trade = only_trade(api)
    found = linked(api, trade)
    assert found["suggested"] == {"setupId": setup["id"], "stop": "47"}
    assert detail(api, trade)["needsReview"] is True
    # nothing is stored until the user confirms: R is not worked out from the plan
    assert detail(api, trade)["risk"] is None
    confirmed = api.post(f"/api/trades/{trade}/plan/confirm-stop")
    assert confirmed.status_code == 200, confirmed.text
    stops = detail(api, trade)["tranches"][0]["stops"]
    assert [(s["kind"], s["price"], s["author"], s["confirmed"]) for s in stops] == [
        ("original", "47", "ann", True)
    ]
    assert linked(api, trade)["suggested"] == {"setupId": setup["id"], "stop": None}
    assert api.post(f"/api/trades/{trade}/plan/confirm-stop").status_code == 409
    api.patch(f"/api/trades/{trade}", json={"setupId": setup["id"]})
    assert linked(api, trade)["suggested"] == {"setupId": None, "stop": None}
    assert detail(api, trade)["risk"] == "30.00"


def test_the_version_saved_before_the_first_fill_is_the_one_used(api, db, value):
    plan = plan_at(api, db, 2)
    api.put(f"/api/plans/{plan}", json=PLAN | {"stop": "45"})
    fill_at(api, 1)
    versions = db.scalars(select(PlanVersion).order_by(PlanVersion.seq)).all()
    db.execute(
        update(PlanVersion)
        .where(PlanVersion.id == versions[0].id)
        .values(created_at=now() - timedelta(days=2))
    )
    db.commit()
    trade = only_trade(api)
    # the change was saved after the fill: the first version stands
    found = linked(api, trade)["plan"]
    assert found["version"]["stop"] == "48" and found["version"]["number"] == 1


def test_another_owner_cannot_link(api, other_api, db, value):
    plan_at(api, db, 2)
    fill_at(api, 1)
    trade = only_trade(api)
    assert other_api.get(f"/api/trades/{trade}/plan").status_code == 404
    assert other_api.put(f"/api/trades/{trade}/plan", json={"planId": None}).status_code == 404


def test_a_planned_stop_past_the_entry_cannot_be_confirmed(api, db, value):
    plan_at(api, db, 2, stop="48")
    fill_at(api, 1, price=47)  # filled below the planned stop
    trade = only_trade(api)
    response = api.post(f"/api/trades/{trade}/plan/confirm-stop")
    assert response.status_code == 422
    assert "below the entry" in response.text
    assert detail(api, trade)["tranches"][0]["stops"] == []


def test_a_plan_let_go_can_be_cancelled_and_is_not_handed_on(api, db, value):
    plan = plan_at(api, db, 3)
    fill_at(api, 2)
    trade = only_trade(api)
    api.put(f"/api/trades/{trade}/plan", json={"planId": None})
    # a later trade in the same ticker does not get the released plan
    fill_at(api, 1.5, side="sell")
    fill_at(api, 1)
    later = [t["id"] for t in trades(api) if t["id"] != trade][0]
    assert linked(api, later)["plan"] is None
    assert plan in {p["id"] for p in linked(api, later)["choices"]}
    assert api.put(f"/api/plans/{plan}", json=PLAN).status_code == 409
    assert api.post(f"/api/plans/{plan}/cancel").status_code == 200


def test_a_users_plan_of_a_trade_that_merges_is_recorded(api, db, value):
    first = plan_at(api, db, 6)
    fill_at(api, 5)
    sell = fill_at(api, 4.5, side="sell")
    second = plan_at(api, db, 4)
    fill_at(api, 3)
    found = {t["id"]: linked(api, t["id"])["plan"] for t in trades(api)}
    assert len(found) == 2, found
    later = next(i for i, p in found.items() if p and p["id"] == second)
    api.put(f"/api/trades/{later}/plan", json={"planId": second})  # the user's own choice
    change = {"executedAt": (now() - timedelta(days=2)).isoformat(), "reason": "made-up"}
    assert api.post(f"/api/fills/{sell}/adjustments", json=change).status_code == 201
    trade = only_trade(api)
    # the joined trade opened before the second plan: the first one covers it
    assert linked(api, trade)["plan"]["id"] == first
    assert second in detail(api, trade)["conflict"]["plan"]


def test_a_renamed_ticker_keeps_its_plan(api, db, value, ann):
    from app.sync.models import SyncChange

    plan = plan_at(api, db, 2, symbol="OLD")
    fill = fill_at(api, 1, symbol="NEW")
    db.add(SyncChange(owner_id=ann.id, fill_id=fill, kind="changed",
                      old={"symbol": "OLD"}, new={"symbol": "NEW"}))  # fmt: skip
    db.commit()
    fill_at(api, 1, symbol="CCC")  # any change links again
    assert linked(api, only_trade(api, symbol="NEW"))["plan"]["id"] == plan


def test_an_account_needs_its_broker(api, value):
    response = api.post("/api/plans", json=PLAN | {"broker": None})
    assert response.status_code == 422
    assert "together" in response.text


# Phase 10da Task 5: the plan against what was done (PLAN-P1-001; D10da-5)


def test_the_plan_against_what_was_done(api, db, value):
    plan = plan_at(api, db, 3)  # entry 50, stop 48, sized from the account
    planned = api.get(f"/api/plans/{plan}").json()["current"]["shares"]
    fill_at(api, 2, quantity=10, price="50.5", orderRef="o1")
    fill_at(api, 1, quantity=5, price="52", orderRef="o2")
    trade = only_trade(api)
    entry = detail(api, trade)["tranches"][0]["id"]
    assert api.post(f"/api/tranches/{entry}/stops", json={"price": "47.5"}).status_code == 201
    shown = linked(api, trade)["plan"]["againstActual"]
    assert shown["entry"] == {
        "planned": "50", "actual": "50.5", "difference": "-0.5", "percent": "-0.01",
    }  # fmt: skip
    # 47.5 is 3 below 50.5; the plan's 48 was 2 below 50
    assert shown["stop"]["actual"] == "47.5" and shown["stop"]["widerBy"] == "1"
    assert shown["shares"]["actual"] == "10" and shown["shares"]["planned"] == planned
    assert shown["adds"] == [{"quantity": "5", "avgEntry": "52"}]
    # the plan shows the same, now that it is linked
    assert api.get(f"/api/plans/{plan}").json()["againstActual"] == shown


def test_no_comparison_without_a_link(api, db, value):
    plan = plan_at(api, db, 3)
    assert api.get(f"/api/plans/{plan}").json()["againstActual"] is None
    fill_at(api, 1, symbol="BBB")
    assert linked(api, only_trade(api, symbol="BBB"))["plan"] is None


def test_an_estimated_stop_is_not_compared(api, db, value):
    from sqlalchemy import update as change

    from app.journal.models import StopEvent

    plan_at(api, db, 3)
    fill_at(api, 1, quantity=10, price="50")
    trade = only_trade(api)
    entry = detail(api, trade)["tranches"][0]["id"]
    assert api.post(f"/api/tranches/{entry}/stops", json={"price": "47"}).status_code == 201
    db.execute(change(StopEvent).values(estimated=True))  # as the import marks a guessed stop
    db.commit()
    stop = linked(api, trade)["plan"]["againstActual"]["stop"]
    assert stop["actual"] is None and "estimate" in stop["why"]
