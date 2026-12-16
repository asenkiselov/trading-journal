"""Task 3: breakdowns and cost of mistakes over the API (PERF-P0-011, 012). Made-up figures."""

import time
from datetime import UTC, datetime
from uuid import UUID

import pytest

from app.plans.models import Plan
from app.rules.models import BreakRow
from tests.performance.helpers import round_trip, typed

AT = datetime(2024, 3, 20, tzinfo=UTC)


def read(api, view, status=200, **params):
    response = api.get(f"/api/statistics/{view}", params=params)
    assert response.status_code == status, response.text
    return response.json()


def trades(api):
    round_trip(api, "AAA", "10", "13", 4)  # +30, entered Monday 4 March, held 1 day
    round_trip(api, "BBB", "10", "9", 7)  # -10, entered Thursday 7 March
    round_trip(api, "CCC", "10", "11", 8)  # +10, entered Friday 8 March
    typed(api, "DDD", "buy", "10", 13)  # open
    return {t["symbol"]: t for t in api.get("/api/trades").json()["items"]}


def a_break(db, owner, trade, rule, cleared=False):
    db.add(BreakRow(
        owner_id=owner.id, trade_id=UUID(trade["id"]), symbol=trade["symbol"], rule=rule,
        cause="made-up", happened_at=AT, retrospective=False, found_at=AT,
        cleared_at=AT if cleared else None,
    ))  # fmt: skip
    db.commit()


def by(rows, key="label"):
    return {row[key]: row for row in rows}


def test_breakdowns_by_every_group(api):
    shown = trades(api)
    setup = api.post("/api/setups", json={"name": "Made-up setup"}).json()["id"]
    api.patch(f"/api/trades/{shown['AAA']['id']}", json={"setupId": setup})
    api.put("/api/rules/sectors", json={"symbol": "AAA", "sector": "Made-up sector"})
    answer = read(api, "breakdowns")
    groups = answer["groups"]
    assert by(groups["setup"])["Made-up setup"]["net"] == "30.00"
    assert by(groups["setup"])["No setup"]["trades"] == 2
    assert by(groups["sector"])["Made-up sector"]["trades"] == 1
    assert by(groups["sector"])["Unassigned"]["net"] == "0.00"
    assert by(groups["direction"])["Long"]["trades"] == 3
    days = by(groups["weekday"])
    assert (days["Monday"]["trades"], days["Thursday"]["trades"], days["Friday"]["trades"]) == (
        1, 1, 1,
    )  # fmt: skip
    assert by(groups["holding"])["1-5 days"]["trades"] == 3
    # same filters as the summary, same provisional state
    summary = api.get("/api/statistics").json()
    assert answer["provisional"] == summary["provisional"]
    for name, rows in groups.items():
        assert sum(r["trades"] for r in rows) == summary["trades"]["counts"]["closed"], name


def test_filters_as_the_summary(api):
    trades(api)
    assert read(api, "breakdowns", direction="short")["groups"]["setup"] == []
    only = read(api, "breakdowns", **{"from": "2024-03-08", "to": "2024-03-09"})
    assert sum(r["trades"] for r in only["groups"]["direction"]) == 2  # exits 8 and 9 March
    read(api, "breakdowns", 422, **{"from": "2024-03-09", "to": "2024-03-01"})
    read(api, "mistakes", 422, direction="sideways")
    read(api, "mistakes", 422, setupId="nope")


def test_mistakes_with_breaks_tags_and_plans(api, db, ann):
    shown = trades(api)
    a_break(db, ann, shown["BBB"], "noStop")
    a_break(db, ann, shown["BBB"], "noPlan")
    a_break(db, ann, shown["CCC"], "reEntry", cleared=True)  # cleared: no longer counts
    a_break(db, ann, shown["DDD"], "noStop")  # open trade: no result yet
    tag = api.post("/api/mistake-tags", json={"name": "Made-up mistake"}).json()["id"]
    assert (
        api.patch(f"/api/trades/{shown['BBB']['id']}", json={"mistakeTagIds": [tag]}).status_code
        == 200
    )
    db.add(Plan(
        owner_id=ann.id, broker="test", account="A1", symbol="AAA", direction="long",
        author="ann", trade_id=UUID(shown["AAA"]["id"]), link_kind="user",
    ))  # fmt: skip
    db.commit()
    answer = read(api, "mistakes")
    overall = by(answer["overall"], "key")
    assert overall["broken"]["trades"] == 1 and overall["broken"]["net"] == "-10.00"
    assert overall["clean"]["trades"] == 2 and overall["clean"]["net"] == "40.00"
    assert [(r["key"], r["trades"]) for r in answer["byRule"]] == [("noPlan", 1), ("noStop", 1)]
    tags = by(answer["byTag"])
    assert tags["Made-up mistake"]["trades"] == 1 and tags["No mistake tag"]["trades"] == 2
    plans = by(answer["plans"], "key")
    assert (plans["planned"]["trades"], plans["unplanned"]["trades"]) == (1, 1)
    # CCC's only plan break is the engine's retrospective one: from before any limits, not counted
    assert plans["unchecked"]["trades"] == 1
    assert "provisional" in answer


def test_breaks_from_before_any_limits_do_not_count(api):
    trades(api)
    engine = [b for b in api.get("/api/breaks").json()["items"] if b["state"] == "retrospective"]
    assert engine  # the engine flags every typed trade as having no plan, retrospectively
    answer = read(api, "mistakes")
    assert answer["byRule"] == [] and by(answer["overall"], "key")["clean"]["trades"] == 3
    assert by(answer["plans"], "key")["unchecked"]["trades"] == 3


def test_another_users_breaks_tags_and_sectors_never_count(api, other_api, db):
    from app.users import find_user

    shown = trades(api)
    theirs = trades(other_api)
    bob = find_user(db, "bob")
    a_break(db, bob, theirs["BBB"], "noStop")
    other_api.put("/api/rules/sectors", json={"symbol": "AAA", "sector": "Their sector"})
    assert read(api, "mistakes")["byRule"] == []
    assert [r["label"] for r in read(api, "breakdowns")["groups"]["sector"]] == ["Unassigned"]
    assert len(shown) == 4


@pytest.mark.parametrize("view", ["breakdowns", "mistakes"])
def test_signed_out_is_refused(client, view):
    assert client.get(f"/api/statistics/{view}").status_code == 401


def test_a_thousand_trades_with_breaks_answer_quickly(api, db, ann):
    from datetime import timedelta
    from decimal import Decimal

    from app.journal.models import FillRecord as Fill
    from app.journal.models import TradeRow
    from app.journal.rebuild import rebuild

    start = datetime(2020, 1, 2, 15, tzinfo=UTC)
    symbols = [f"S{n}" for n in range(50)]
    for i in range(1000):
        day = start + timedelta(days=i)
        for side, price, hours in (("buy", 10, 0), ("sell", 11 if i % 3 else 9, 1)):
            db.add(Fill(
                owner_id=ann.id, broker="test", account="A1", symbol=symbols[i % 50],
                instrument_type="STK", side=side, quantity=Decimal(10), price=Decimal(price),
                commission=Decimal(0), executed_at=day + timedelta(hours=hours),
                execution_ref=f"p{i}-{side}", source="synced",
            ))  # fmt: skip
    db.flush()
    for symbol in symbols:
        rebuild(db, ann.id, "test", "A1", symbol)
    for n, row in enumerate(db.query(TradeRow).filter_by(owner_id=ann.id)):
        if n % 4 == 0:
            db.add(BreakRow(
                owner_id=ann.id, trade_id=row.id, symbol=row.symbol, rule="noStop",
                cause="made-up", happened_at=AT, retrospective=False, found_at=AT,
            ))  # fmt: skip
    db.commit()
    for view in ("breakdowns", "mistakes"):
        began = time.perf_counter()
        answer = read(api, view)
        assert time.perf_counter() - began < 2, view
    assert by(answer["overall"], "key")["broken"]["trades"] == 250


def test_a_voided_trade_or_someone_elses_break_never_counts(api, other_api, db, ann):
    from app.users import find_user

    shown = trades(api)
    # voiding re-runs the rule check, which would clear a made-up break: void first
    voided = api.post(f"/api/trades/{shown['BBB']['id']}/void", json={"reason": "x"})
    assert voided.status_code == 200
    a_break(db, ann, shown["BBB"], "noStop")
    a_break(db, find_user(db, "bob"), shown["AAA"], "reEntry")  # bob's row, ann's trade
    answer = read(api, "mistakes")
    assert answer["byRule"] == []
    assert sum(r["trades"] for r in answer["overall"]) == 2  # BBB is voided


def test_trades_never_checked_against_the_rules_are_said(api, db, ann):
    from sqlalchemy import delete

    from app.rules.models import BreakCheck

    trades(api)
    db.execute(delete(BreakCheck).where(BreakCheck.owner_id == ann.id))
    db.commit()
    reasons = read(api, "mistakes")["provisional"]["reasons"]
    assert "The trades have not been checked against the rules yet." in reasons


def test_failed_or_incomplete_rule_checks_make_the_costs_provisional(api, db, ann):
    from app.rules.models import BreakCheck

    shown = trades(api)
    assert read(api, "mistakes")["provisional"] == api.get("/api/statistics").json()["provisional"]
    check = db.get(BreakCheck, ann.id) or BreakCheck(owner_id=ann.id, unknown=[])
    check.failed_at = AT
    check.unknown = [{"tradeId": shown["BBB"]["id"], "rules": ["noPlan"]},
                     {"tradeId": shown["DDD"]["id"], "rules": ["noPlan"]}]  # fmt: skip
    db.add(check)
    db.commit()
    answer = read(api, "mistakes")
    assert answer["provisional"]["provisional"] is True
    reasons = answer["provisional"]["reasons"]
    assert "The last rule check failed, so some breaks may be missing." in reasons
    # only closed trades in the figures are counted: DDD is open
    assert "1 trade could not be checked for every rule, so it may count as clean." in reasons
