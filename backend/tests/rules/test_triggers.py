"""RUL-P0-018: whatever can change a result is followed by a new check."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.journal.models import TradeRow
from app.rules import breaks, evaluate
from app.rules.breaks import refresh_everyone
from app.rules.models import BreakCheck, BreakRow
from app.sync import command, run
from app.sync.models import SyncRun
from tests.importer.factories import row, workbook
from tests.journal.helpers import add, body, detail, trades
from tests.rules.conftest import BLANK
from tests.sync.conftest import ScriptedConnector
from tests.sync.fixtures import report, statement, trade, value

CHECKED = {
    ("POST", "/api/fills"),
    ("POST", "/api/fills/{fill_id}/adjustments"),
    ("POST", "/api/fills/{fill_id}/void"),
    ("PATCH", "/api/trades/{trade_id}"),
    ("POST", "/api/trades/{trade_id}/void"),
    ("POST", "/api/tranches/{tranche_id}/stops"),
    ("POST", "/api/tranches/{tranche_id}/stop-corrections"),
    ("POST", "/api/import/apply"),
    ("POST", "/api/rules/limits"),
    ("POST", "/api/rules/bans"),
    ("POST", "/api/rules/bans/{ban_id}/end"),
    ("PUT", "/api/rules/sectors"),
    ("POST", "/api/plans"),
    ("PUT", "/api/plans/{plan_id}"),
    ("POST", "/api/plans/{plan_id}/cancel"),
    ("POST", "/api/trades/{trade_id}/merge"),
    ("POST", "/api/tranches/{tranche_id}/split"),
    ("POST", "/api/trades/{trade_id}/grouping/reset"),
    ("POST", "/api/sync/file"),
    ("POST", "/api/splits"),
    ("POST", "/api/plans/{plan_id}/accept"),
    ("PUT", "/api/trades/{trade_id}/plan"),
    ("POST", "/api/trades/{trade_id}/plan/confirm-stop"),
    ("POST", "/api/agent-entries/{entry_id}/confirm"),  # tested in tests/agents/test_confirm.py
    ("POST", "/api/agent-entries/{entry_id}/replace"),  # the same path as confirm
}
# a reason changes no result; what the others change is not read by any check
NOT_READ = {
    ("POST", "/api/splits/preview"),  # a preview changes nothing
    ("POST", "/api/analyses"),  # research is read by people and agents, not by the rules
    ("POST", "/api/analyses/{analysis_id}/share"),
    ("POST", "/api/analyses/{analysis_id}/unshare"),
    ("PUT", "/api/breaks/{break_id}/reason"),
    ("POST", "/api/sessions"),
    ("DELETE", "/api/sessions/current"),
    ("POST", "/api/setups"),
    ("PATCH", "/api/setups/{setup_id}"),
    ("DELETE", "/api/setups/{setup_id}"),
    ("POST", "/api/exit-reasons"),
    ("PATCH", "/api/exit-reasons/{entry_id}"),
    ("DELETE", "/api/exit-reasons/{entry_id}"),
    ("POST", "/api/mistake-tags"),
    ("PATCH", "/api/mistake-tags/{entry_id}"),
    ("DELETE", "/api/mistake-tags/{entry_id}"),
    ("POST", "/api/trades/{trade_id}/attachments"),
    ("DELETE", "/api/attachments/{attachment_id}"),
    ("POST", "/api/import/workbook"),
    ("PUT", "/api/import/setup-map"),
    ("PUT", "/api/import/rows/{row_id}"),
    ("POST", "/api/import/accept"),  # records a statement; changes no trade
    ("POST", "/api/account/cash"),
    ("PUT", "/api/account/cash/{item_id}"),
    ("POST", "/api/account/cash/{item_id}/void"),
    ("POST", "/api/account/cash/{item_id}/match"),
    ("PUT", "/api/connections/ibkr"),
    ("POST", "/api/sync"),  # only asks for a sync; the sync itself checks
    ("POST", "/api/plans/size"),  # saves nothing
    ("POST", "/api/watchlist"),
    ("PATCH", "/api/watchlist/{entry_id}"),
    ("POST", "/api/agent-keys"),
    ("POST", "/api/agent-keys/{key_id}/revoke"),
    # an offered value counts nowhere until it is confirmed (D8ba-4)
    ("POST", "/api/trades/{trade_id}/agent-entries"),
    ("POST", "/api/rules/sectors/agent-entries"),
    ("POST", "/api/agent-entries/{entry_id}/reject"),
    ("POST", "/api/bars"),  # daily prices: read by exit quality and the S&P line, never by a rule
}


def test_every_route_that_changes_something_is_known_here(client):
    """A new one must be added to one of the lists, and to the tests below if it is checked."""
    changing = {
        (method.upper(), path)
        for path, operations in client.app.openapi()["paths"].items()
        for method in operations
        if method != "get"
    }
    assert changing == CHECKED | NOT_READ


@pytest.fixture
def current(db):
    """The open breaks as (symbol, rule)."""

    def current():
        db.expire_all()
        rows = db.scalars(select(BreakRow).where(BreakRow.cleared_at.is_(None)))
        return {(r.symbol, r.rule) for r in rows}

    return current


def ok(response):
    assert response.status_code in (200, 201), response.text
    return response.json()


def first_trade(api, symbol="AAA"):
    return detail(api, trades(api, symbol=symbol)[0]["id"])


def test_adding_correcting_and_voiding_a_fill(api, past_limits, current):
    past_limits(openPositions="1")
    first = add(api, "buy", 10, 50, day=4, symbol="AAA")
    assert current() == set()
    second = add(api, "buy", 10, 50, day=5, symbol="BBB")
    assert current() == {("BBB", "openPositions")}
    change = {"executedAt": "2024-03-06T15:00:00Z", "reason": "x"}
    ok(api.post(f"/api/fills/{first}/adjustments", json=change))
    assert current() == {("AAA", "openPositions")}
    ok(api.post(f"/api/fills/{second}/void", json={"reason": "x"}))
    assert current() == set()


def test_voiding_a_trade(api, past_limits, current):
    past_limits(openPositions="1")
    add(api, "buy", 10, 50, day=4, symbol="AAA")
    add(api, "buy", 10, 50, day=5, symbol="BBB")
    ok(api.post(f"/api/trades/{first_trade(api)['id']}/void", json={"reason": "x"}))
    assert current() == set()


def test_stops(api, past_limits, current):
    past_limits(stopDistance="9")
    add(api, "buy", 10, 50)
    entry = first_trade(api)["tranches"][0]["id"]
    ok(api.post(f"/api/tranches/{entry}/stops", json={"price": "40", "at": "2024-03-04T15:00:00Z"}))
    assert current() == {("AAA", "stopDistance")}
    ok(api.post(f"/api/tranches/{entry}/stop-corrections", json={"price": "47", "reason": "x"}))
    assert current() == set()
    ok(api.post(f"/api/tranches/{entry}/stops", json={"price": "46", "at": "2024-03-04T16:00:00Z"}))
    assert current() == {("AAA", "stopMoved")}


def test_the_setup_and_no_plan(api, past_limits, current, db, ann):
    past_limits()
    add(api, "buy", 10, 50)
    path = f"/api/trades/{first_trade(api)['id']}"
    ok(api.patch(path, json={"noPlan": True}))
    assert current() == {("AAA", "noPlan")}
    setup = ok(api.post("/api/setups", json={"name": "made up"}))["id"]
    ok(api.patch(path, json={"noPlan": False, "setupId": setup}))
    assert current() == set()


def test_limits_and_sectors(api, past_limits, current, save):
    add(api, "buy", 10, 50, day=4, symbol="AAA")
    add(api, "buy", 10, 50, day=5, symbol="BBB")
    save(drawdown={"positionsPerSector": "1"})
    assert current() == set()
    for symbol in ("AAA", "BBB"):
        ok(api.put("/api/rules/sectors", json={"symbol": symbol, "sector": "Energy"}))
    assert current() == {("BBB", "positionsPerSector")}
    save(drawdown=BLANK)
    assert current() == set()


def test_bans(api, past_limits, current, db, ann):
    """A ban counts only for what comes after it, so only the check itself can be seen."""
    past_limits()
    day = run.today() + timedelta(days=1)
    dates = {"fromDate": day.isoformat(), "untilDate": day.isoformat(), "reason": "x"}
    ban = ok(api.post("/api/rules/bans", json={"symbol": "AAA", **dates}))["bans"][0]
    checked = db.get(BreakCheck, ann.id).checked_at
    ok(api.post(f"/api/rules/bans/{ban['id']}/end"))
    db.expire_all()
    assert db.get(BreakCheck, ann.id).checked_at > checked


def test_the_workbook_import(api, past_limits, current):
    past_limits(stopDistance="9")
    add(api, "buy", 10, 50, day=4)
    add(api, "sell", 10, 60, day=6)
    ok(api.post("/api/import/workbook", content=workbook([row(stop=45)])))
    shown = ok(api.put("/api/import/setup-map", json={"text": "breakout", "noPlan": True}))
    assert current() == set()  # a preview changes nothing
    ok(api.post("/api/import/apply", json={"token": shown["preview"]["token"]}))
    assert ("AAA", "noPlan") in current()


def synced(*trades, **content):
    return report(
        statement(day="20240301", values=[value("10000", day="20240301")]),
        statement(day="20240304", trades=list(trades), **content),
    )


def sync(engine, live_settings, connection, raw):
    return run.run_sync(
        engine,
        live_settings,
        connection.id,
        ScriptedConnector(raw),
        today=date(2024, 3, 5),
        pause=lambda seconds: None,
    )


def test_a_sync_counts_a_missing_stop_once_the_day_is_over(
    engine, live_settings, connection, past_limits, current
):
    past_limits(positionSize="1")
    raw = synced(trade("e1", "BUY", 10, 50))
    assert sync(engine, live_settings, connection, raw) == "ok"
    # the test runs long after the day of the entry, as the sync does
    assert current() == {("AAA", "noStop"), ("AAA", "positionSize")}


def test_a_failed_check_does_not_fail_the_sync(
    engine, live_settings, connection, past_limits, db, ann, monkeypatch
):
    def broken(facts):
        raise ValueError("made up")

    monkeypatch.setattr(evaluate, "check_all", broken)
    raw = synced(trade("e1", "BUY", 10, 50))
    assert sync(engine, live_settings, connection, raw) == "ok"
    assert db.scalar(select(SyncRun.status)) == "ok" and db.scalar(select(TradeRow.symbol)) == "AAA"
    assert db.get(BreakCheck, ann.id).error == "ValueError"


def test_not_even_a_check_that_cannot_be_saved_fails_the_sync(
    engine, live_settings, connection, db, ann, monkeypatch
):
    def broken(db, owner_id):
        raise RuntimeError("made up")

    monkeypatch.setattr(breaks, "refresh", broken)
    assert sync(engine, live_settings, connection, synced(trade("e1", "BUY", 10, 50))) == "ok"
    assert db.scalar(select(SyncRun.status)) == "ok"
    check = db.get(BreakCheck, ann.id)  # so that the screen can say it
    assert (bool(check.failed_at), check.error) == (True, "RuntimeError")


def test_a_failed_check_does_not_fail_an_edit(api, past_limits, monkeypatch):
    def broken(facts):
        raise ValueError("made up")

    monkeypatch.setattr(evaluate, "check_all", broken)
    assert api.post("/api/fills", json=body("buy", 10, 50)).status_code == 201
    assert len(trades(api)) == 1


def test_reading_stored_reports_again(
    engine, live_settings, connection, past_limits, current, db, ann, monkeypatch
):
    past_limits(positionSize="1")
    sync(engine, live_settings, connection, synced(trade("e1", "BUY", 10, 50)))
    before = current()
    db.query(BreakRow).delete()
    db.commit()
    monkeypatch.setattr(run, "connector_for", lambda settings: ScriptedConnector())
    assert command.main(["reprocess", "--user", "ann"], live_settings) == 0
    assert current() == before


def test_the_first_start_finds_the_breaks_of_trades_already_there(
    api, other_api, past_limits, current, db, engine, ann
):
    past_limits(openPositions="0")
    add(api, "buy", 10, 50)
    add(other_api, "buy", 10, 50)
    db.query(BreakRow).delete()
    db.query(BreakCheck).delete()
    db.commit()
    refresh_everyone(engine)
    assert current() == {("AAA", "openPositions")}
    db.expire_all()
    assert len(db.scalars(select(BreakCheck)).all()) == 2
    assert all(
        c.checked_at > datetime(2024, 1, 1, tzinfo=UTC) for c in db.scalars(select(BreakCheck))
    )


@pytest.mark.with_plans
def test_choosing_a_plan_or_none(api, current, db, ann):
    from sqlalchemy import update

    from app.models import now
    from app.plans.models import Plan, PlanVersion
    from tests.plans.helpers import new_plan

    plan = new_plan(api)["id"]
    then = now() - timedelta(days=2)
    db.execute(update(Plan).values(identified_at=then))
    db.execute(update(PlanVersion).values(created_at=then))
    db.commit()
    add(api, "buy", 10, 50, executedAt=(now() - timedelta(days=1)).isoformat())
    path = f"/api/trades/{trades(api)[0]['id']}/plan"
    assert ok(api.get(path))["plan"]["id"] == plan
    assert current() == set()
    ok(api.put(path, json={"planId": None}))
    assert current() == {("AAA", "noPlan")}
    ok(api.put(path, json={"planId": plan}))
    assert current() == set()


def test_merging_and_undoing_entries(api, past_limits, current):
    """TRD-P1-001: a merged entry's stop is measured from the merged average."""
    past_limits(stopDistance="9")
    add(api, "buy", 10, 50, day=4, orderRef="o1")
    add(api, "buy", 10, 60, day=5, orderRef="o2")
    trade = first_trade(api)
    first, second = (t["id"] for t in trade["tranches"])
    ok(api.post(f"/api/tranches/{first}/stops", json={"price": "46", "at": "2024-03-04T15:00:00Z"}))
    assert current() == set()
    # 46 against an average of 55 is more than 9% away
    ok(api.post(f"/api/trades/{trade['id']}/merge", json={"trancheIds": [first, second]}))
    assert current() == {("AAA", "stopDistance")}
    ok(api.post(f"/api/trades/{trade['id']}/grouping/reset"))
    assert current() == set()


def test_a_loaded_flex_file_checks_the_rules(api, connection, past_limits, current):
    """Phase 10db: a downloaded file is checked as a sync is (SYNC-P1-001)."""
    past_limits(positionSize="1")
    raw = synced(trade("e1", "BUY", 10, 50))
    sent = api.post("/api/sync/file", content=raw, headers={"content-type": "application/xml"})
    assert sent.status_code == 201, sent.text
    assert current() == {("AAA", "noStop"), ("AAA", "positionSize")}


def test_a_stock_split_checks_the_rules(api, db, ann):
    """Phase 10db: confirming a split changes fills, so the rules are checked again."""
    from app.rules.models import BreakCheck

    ok(api.post("/api/fills", json=body("buy", 10, 50, day=4)))
    db.expire_all()
    before = db.get(BreakCheck, ann.id).checked_at
    split = {"broker": "test", "account": "A1", "symbol": "AAA", "day": "2024-03-10",
             "newShares": 2, "oldShares": 1}  # fmt: skip
    ok(api.post("/api/splits/preview", json=split))
    db.expire_all()
    assert db.get(BreakCheck, ann.id).checked_at == before  # a preview checks nothing
    listed = [f["fillId"] for f in ok(api.post("/api/splits/preview", json=split))["fills"]]
    ok(api.post("/api/splits", json=split | {"fillIds": listed}))
    db.expire_all()
    assert db.get(BreakCheck, ann.id).checked_at > before
