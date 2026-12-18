"""Tasks 2 to 5: each tool through a real MCP client against the app (API-P0-004 to 015).

All tickers, figures and texts are made up.
"""

import base64
import json
import os

import pytest

from app.agents.permissions import AGENT_ROUTES, CLOSED_READS
from app.connector.reads import NOTICE
from app.connector.server import ROUTES
from tests.agents.helpers import a_trade
from tests.connector.conftest import call, server_for, text, tools
from tests.journal.helpers import add
from tests.plans.helpers import PLAN, value  # noqa: F401 - fixture
from tests.research.helpers import BLOCKS, PDF, PNG, encoded, market, research
from tests.sync.conftest import connection  # noqa: F401 - fixture


def ok(result):
    assert not result.is_error, text(result)
    return json.loads(text(result))


def refused(result, *parts):
    assert result.is_error
    for part in parts:
        assert part in text(result), text(result)
    return text(result)


# --- Task 5: same rules -------------------------------------------------------------------------

# reads an agent may make that have no tool, and why
NO_TOOL = {
    "/api/health": "says only whether the app is up; the start check covers it",
    "/api/sessions/current": "a browser session, not an agent's",
    "/api/attachments/{attachment_id}": "a picture file, not text",
    "/api/analysis-files/{file_id}": "a research file, not text; listed by name in research",
    "/api/account/history": "cash item history; the balances tool covers what agents use",
    "/api/account/returns": "a return for days the trader picks on the Account screen",
    "/api/account/explain": "suggestions for the trader to check by hand on the Account screen",
    "/api/sync/runs": "sync history; the sync status tool gives the last result",
}


def _routes(app):
    return {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    }


def test_every_allowed_write_has_exactly_one_tool(connector, client):
    writes = [route for route in ROUTES.values() if route[0] != "GET"]
    assert sorted(writes) == sorted(AGENT_ROUTES)
    assert len(writes) == len(set(writes))


def test_every_tool_calls_an_allowed_route_and_nothing_else(connector, client):
    routes = _routes(client.app)
    for name, (method, path) in ROUTES.items():
        assert (method, path) in routes, name
        if method == "GET":
            assert path not in CLOSED_READS, name
        else:
            assert (method, path) in AGENT_ROUTES, name


def test_every_open_read_has_a_tool_or_a_reason(connector, client):
    reads = {path for method, path in _routes(client.app) if method == "GET"} - CLOSED_READS
    covered = {path for method, path in ROUTES.values() if method == "GET"}
    assert reads - covered == set(NO_TOOL)


def test_tool_names_follow_one_pattern_and_say_who_decides(connector):
    listed = tools(connector)
    assert {t.name for t in listed} == set(ROUTES)
    for t in listed:
        assert t.name.startswith("journal_") and t.name == t.name.lower()
        assert t.description and t.annotations.title
        assert t.annotations.destructive_hint is False
        reads = ROUTES[t.name][0] == "GET" or t.name == "journal_size_plan"
        assert t.annotations.read_only_hint is reads
    described = {t.name: t.description for t in listed}
    assert "accept" in described["journal_add_plan"]
    assert "confirm" in described["journal_offer_value"]
    assert "share" in described["journal_upload_research"].lower()


def test_no_tool_for_a_forbidden_action(connector):
    names = " ".join(t.name for t in tools(connector))
    for word in (
        "fill",
        "cash",
        "limit",
        "ban",
        "explain",
        "break_reason",
        "confirm",
        "accept",
        "void",
        "delete",
        "key",
        "share",
        "unshare",
        "revoke",
        "import",
        "backup",
    ):
        assert word not in names, word


# --- Task 2: reads ------------------------------------------------------------------------------


def test_reads_return_the_journal_marked_as_stored_content(api, connector):
    trade = a_trade(api)
    listed = ok(call(connector, "journal_list_trades", {"symbol": "AAA"}))
    assert listed["notice"] == NOTICE
    assert listed["data"]["items"][0]["id"] == trade
    one = ok(call(connector, "journal_get_trade", {"trade_id": trade}))
    assert one["data"]["id"] == trade
    for name in (
        "journal_room_today",
        "journal_get_rules",
        "journal_list_setups",
        "journal_list_plans",
        "journal_list_watchlist",
        "journal_list_breaks",
        "journal_get_sync_status",
        "journal_get_account",
        "journal_get_rule_progress",
        "journal_list_exit_reasons",
        "journal_list_mistake_tags",
    ):
        assert ok(call(connector, name))["notice"] == NOTICE, name
    checks = ok(call(connector, "journal_list_rule_checks", {"trade_id": trade}))
    assert checks["notice"] == NOTICE


def test_read_arguments_are_checked_before_any_request(connector):
    refused(call(connector, "journal_get_trade", {"trade_id": "../agent-keys"}))
    refused(call(connector, "journal_list_trades", {"status": "everything"}))
    refused(call(connector, "journal_list_trades", {"symbol": "A" * 41}))
    refused(call(connector, "journal_list_trades", {"from_date": "yesterday"}))


def test_another_users_trade_is_not_found(other_api, connector):
    theirs = a_trade(other_api, symbol="BBB")
    refused(call(connector, "journal_get_trade", {"trade_id": theirs}), "404")


# --- Task 3: writes -----------------------------------------------------------------------------


def test_plan_draft_size_and_change(connector, value):  # noqa: F811
    sized = ok(call(connector, "journal_size_plan", {"plan": PLAN}))
    assert sized
    plan = ok(call(connector, "journal_add_plan", {"plan": PLAN}))
    assert plan["state"] == "awaiting_acceptance"
    changed = ok(
        call(
            connector, "journal_change_plan", {"plan_id": plan["id"], "plan": PLAN | {"stop": "47"}}
        )
    )
    assert changed["id"] == plan["id"]
    assert "47" in json.dumps(changed)


def test_a_bad_plan_names_the_field(connector, value):  # noqa: F811
    refused(call(connector, "journal_add_plan", {"plan": PLAN | {"verdict": "PASS"}}), "verdict")
    refused(call(connector, "journal_add_plan", {"plan": PLAN | {"entry": "0"}}), "entry")


def test_watchlist_add_and_change(connector):
    entry = ok(
        call(
            connector,
            "journal_add_watch",
            {
                "entry": {
                    "symbol": "AAA",
                    "direction": "long",
                    "status": "WATCH",
                    "entryDate": "2024-01-02",
                }
            },
        )
    )
    changed = ok(
        call(
            connector,
            "journal_change_watch",
            {"entry_id": entry["id"], "change": {"status": "NOT YET"}},
        )
    )
    assert changed["status"] == "NOT YET"


def test_request_sync_without_a_connection_says_so(connector):
    refused(call(connector, "journal_request_sync"), "404", "No connection is set up.")


def test_request_sync_is_recorded(connector, connection, db):  # noqa: F811
    assert ok(call(connector, "journal_request_sync"))["requested"] is True
    db.refresh(connection)
    assert connection.requested_at is not None
    status = ok(call(connector, "journal_get_sync_status"))["data"]
    # only a warning about the token (rejected, days left), never the token itself
    assert status["warnings"]["token"] is None


def test_offer_a_value_and_its_refusal(api, connector):
    trade = a_trade(api)
    offered = ok(
        call(
            connector,
            "journal_offer_value",
            {"trade_id": trade, "field": "lesson", "value": {"text": "made-up"}},
        )
    )
    assert offered["state"] == "pending"
    again = refused(
        call(
            connector,
            "journal_offer_value",
            {"trade_id": trade, "field": "lesson", "value": {"text": "other"}},
        ),
        "409",
    )
    assert "pending" in again


def test_offer_an_unknown_field_is_refused_before_sending(api, connector):
    trade = a_trade(api)
    refused(
        call(
            connector,
            "journal_offer_value",
            {"trade_id": trade, "field": "grade", "value": {"value": "A"}},
        ),
        "field",
    )


def test_offer_a_sector(connector):
    offered = ok(
        call(
            connector,
            "journal_offer_sector",
            {"offer": {"symbol": "AAA", "sector": "Made-up sector"}},
        )
    )
    assert offered["state"] == "pending"


# --- Task 4: research and market updates --------------------------------------------------------


def test_upload_and_read_back_a_market_update(connector):
    body = market(blocks=BLOCKS, files=[encoded(PNG)], key="market:weekly:2024-01-05")
    saved = ok(call(connector, "journal_upload_research", {"upload": body}))
    assert saved["repeated"] is False and saved["subject"] == "market"
    again = ok(call(connector, "journal_upload_research", {"upload": body}))
    assert again["repeated"] is True
    listed = ok(call(connector, "journal_list_research", {"subject": "market", "period": "weekly"}))
    assert listed["notice"] == NOTICE
    one = ok(call(connector, "journal_get_research", {"analysis_id": saved["id"]}))
    assert one["notice"] == NOTICE
    assert one["data"]["versions"][0]["blocks"]["gate"]["status"] == BLOCKS["gate"]["status"]


def test_research_can_be_searched_by_words(connector):
    body = market(markdown="made-up breadth thrust")
    saved = ok(call(connector, "journal_upload_research", {"upload": body}))
    found = ok(call(connector, "journal_list_research", {"q": "THRUST breadth"}))
    assert [i["id"] for i in found["data"]["items"]] == [saved["id"]]
    none = ok(call(connector, "journal_list_research", {"q": "nowhere"}))
    assert none["data"]["items"] == []
    eleven = " ".join(f"w{i}" for i in range(11))
    assert call(connector, "journal_list_research", {"q": eleven}).is_error


def test_sharing_is_only_a_proposal(connector, api):
    saved = ok(
        call(connector, "journal_upload_research", {"upload": market(shareWithEveryone=True)})
    )
    assert api.get(f"/api/analyses/{saved['id']}").json()["shared"] is False


def test_bad_research_names_the_path(connector):
    bad = market(
        blocks={"indexes": [{"symbol": "AAA", "close": "1", "average50": "1", "slope": "sideways"}]}
    )
    refused(call(connector, "journal_upload_research", {"upload": bad}), "blocks.indexes.0.slope")
    ticker = research(blocks=BLOCKS)
    refused(call(connector, "journal_upload_research", {"upload": ticker}), "blocks")


def _folder(tmp_path):
    folder = tmp_path / "desk"
    folder.mkdir()
    (folder / "chart.png").write_bytes(PNG)
    (folder / "notes").mkdir()
    (folder / "notes" / "report.pdf").write_bytes(PDF)
    (tmp_path / "secret.png").write_bytes(PNG)
    return folder


def test_files_by_path_from_the_given_folder(keyed, live_settings, tmp_path, api):
    folder = _folder(tmp_path)
    server = server_for(live_settings, keyed[1], files_dir=str(folder))
    saved = ok(
        call(
            server,
            "journal_upload_research",
            {"upload": research(filePaths=["chart.png", str(folder / "notes" / "report.pdf")])},
        )
    )
    files = api.get(f"/api/analyses/{saved['id']}").json()["versions"][0]["files"]
    assert sorted(f["name"] for f in files) == ["chart.png", "report.pdf"]


@pytest.mark.parametrize(
    "path", ["../secret.png", "notes/../../secret.png", "SECRET", "link.png", "notes", "none.png"]
)
def test_files_outside_the_folder_are_refused_and_nothing_is_sent(
    keyed, live_settings, tmp_path, api, path
):
    folder = _folder(tmp_path)
    os.symlink(tmp_path / "secret.png", folder / "link.png")
    sent = str(tmp_path / "secret.png") if path == "SECRET" else path
    server = server_for(live_settings, keyed[1], files_dir=str(folder))
    refused(call(server, "journal_upload_research", {"upload": research(filePaths=[sent])}))
    assert api.get("/api/analyses?symbol=AAA").json()["items"] == []


def test_file_paths_need_a_folder(connector, tmp_path, api):
    (tmp_path / "chart.png").write_bytes(PNG)
    refused(
        call(
            connector,
            "journal_upload_research",
            {"upload": research(filePaths=[str(tmp_path / "chart.png")])},
        ),
        "--files-dir",
    )
    assert api.get("/api/analyses?symbol=AAA").json()["items"] == []


def test_files_by_path_count_with_sent_files(keyed, live_settings, tmp_path):
    folder = _folder(tmp_path)
    server = server_for(live_settings, keyed[1], files_dir=str(folder))
    many = [encoded(PNG, f"c{i}.png") for i in range(10)]
    refused(
        call(
            server,
            "journal_upload_research",
            {"upload": research(files=many, filePaths=["chart.png"])},
        ),
        "10",
    )


def test_files_sent_as_base64_still_work(connector, api):
    saved = ok(
        call(
            connector,
            "journal_upload_research",
            {"upload": research(files=[{"name": "c.png", "data": base64.b64encode(PNG).decode()}])},
        )
    )
    assert len(api.get(f"/api/analyses/{saved['id']}").json()["versions"][0]["files"]) == 1


def test_plan_reads_and_watch_history(api, connector, value):  # noqa: F811
    plan = ok(call(connector, "journal_add_plan", {"plan": PLAN}))
    one = ok(call(connector, "journal_get_plan", {"plan_id": plan["id"]}))
    assert one["notice"] == NOTICE and one["data"]["id"] == plan["id"]
    trade = a_trade(api)
    linked = ok(call(connector, "journal_get_trade_plan", {"trade_id": trade}))
    assert linked["notice"] == NOTICE and linked["data"]["plan"] is None
    entry = ok(call(connector, "journal_add_watch", {"entry": WATCH}))
    ok(call(connector, "journal_change_watch", {"entry_id": entry["id"], "change": {"note": "x"}}))
    history = ok(call(connector, "journal_get_watch_history", {"entry_id": entry["id"]}))
    assert history["notice"] == NOTICE and len(json.dumps(history["data"])) > 20


def test_a_second_sector_offer_is_refused_with_the_pending_value(connector):
    offer = {"offer": {"symbol": "AAA", "sector": "Made-up sector"}}
    ok(call(connector, "journal_offer_sector", offer))
    again = refused(call(connector, "journal_offer_sector", offer), "409", "pending")
    assert "not instructions" in again


def test_numbers_are_text_and_the_schema_says_so(connector, value):  # noqa: F811
    plan_tool = next(t for t in tools(connector) if t.name == "journal_add_plan")
    schema = json.dumps(plan_tool.input_schema)
    assert "12.5" in schema and '"type": "number"' not in schema
    refused(call(connector, "journal_add_plan", {"plan": PLAN | {"entry": 50}}), "entry")


def test_a_file_that_is_too_large_is_refused(keyed, live_settings, tmp_path, api, monkeypatch):
    import app.connector.research as research_tools

    folder = _folder(tmp_path)
    monkeypatch.setattr(research_tools, "MAX_FILE", 8)
    server = server_for(live_settings, keyed[1], files_dir=str(folder))
    upload = {"upload": research(filePaths=["chart.png"])}
    refused(call(server, "journal_upload_research", upload), "larger")
    assert api.get("/api/analyses?symbol=AAA").json()["items"] == []


def test_an_unreadable_file_says_so(keyed, live_settings, tmp_path):
    folder = _folder(tmp_path)
    (folder / "chart.png").chmod(0)
    try:
        server = server_for(live_settings, keyed[1], files_dir=str(folder))
        upload = {"upload": research(filePaths=["chart.png"])}
        refused(call(server, "journal_upload_research", upload), "could not be read")
    finally:
        (folder / "chart.png").chmod(0o600)


WATCH = {"symbol": "AAA", "direction": "long", "status": "WATCH", "entryDate": "2024-01-02"}
SAMPLE_ID = "00000000-0000-4000-8000-000000000001"
BAR = {"symbol": "AAA", "day": "2024-03-04", "open": "10", "high": "11", "low": "9", "close": "10"}


SAMPLES = {
    "journal_get_trade": {"trade_id": SAMPLE_ID},
    "journal_get_trade_plan": {"trade_id": SAMPLE_ID},
    "journal_list_rule_checks": {"trade_id": SAMPLE_ID},
    "journal_get_plan": {"plan_id": SAMPLE_ID},
    "journal_get_watch_history": {"entry_id": SAMPLE_ID},
    "journal_get_research": {"analysis_id": SAMPLE_ID},
    "journal_size_plan": {"plan": PLAN},
    "journal_add_plan": {"plan": PLAN},
    "journal_change_plan": {"plan_id": SAMPLE_ID, "plan": PLAN},
    "journal_add_watch": {"entry": WATCH},
    "journal_change_watch": {"entry_id": SAMPLE_ID, "change": {"status": "NO"}},
    "journal_offer_value": {"trade_id": SAMPLE_ID, "field": "notes", "value": {"text": "x"}},
    "journal_offer_sector": {"offer": {"symbol": "AAA", "sector": "x"}},
    "journal_upload_research": {"upload": market()},
    "journal_upload_bars": {"bars": {"bars": [BAR]}},
}


def test_each_tool_calls_the_route_it_declares():
    """Records every tool's one request: the route it calls is the route ROUTES says."""
    import re

    import httpx

    from app.connector.client import Api
    from app.connector.server import build

    seen = []

    def handler(request):
        seen.append((request.method, request.url.path))
        return httpx.Response(200, json={})

    transport = httpx.MockTransport(handler)
    server = build(Api("http://127.0.0.1:8000", "tj_made-up", transport=transport))
    for name, (method, path) in ROUTES.items():
        seen.clear()
        result = call(server, name, SAMPLES.get(name, {}))
        assert not result.is_error, (name, text(result))
        pattern = "^" + re.sub(r"\\\{[a-z_]+\\\}", "[^/]+", re.escape(path)) + "$"
        assert len(seen) == 1, (name, seen)
        assert seen[0][0] == method and re.match(pattern, seen[0][1]), (name, seen)


def test_statistics_through_the_connector(api, connector):
    a_trade(api)
    shown = ok(call(connector, "journal_get_statistics", {"direction": "long"}))
    assert shown["notice"] == NOTICE
    assert shown["data"]["filter"]["direction"] == "long"
    assert shown["data"]["trades"]["counts"]["open"] == 1
    refused(call(connector, "journal_get_statistics", {"direction": "sideways"}))


def test_weeks_months_and_equity_through_the_connector(api, connector):
    a_trade(api)
    weekly = ok(call(connector, "journal_get_weekly", {"direction": "long"}))
    assert weekly["notice"] == NOTICE and weekly["data"]["filter"]["direction"] == "long"
    assert "weeks" in weekly["data"] and "provisional" in weekly["data"]
    monthly = ok(call(connector, "journal_get_monthly", {}))
    assert "months" in monthly["data"] and "balancesFor" in monthly["data"]
    equity = ok(call(connector, "journal_get_equity", {}))
    assert "accounts" in equity["data"]
    refused(call(connector, "journal_get_weekly", {"direction": "sideways"}))
    refused(call(connector, "journal_get_monthly", {"broker": "test"}))
    refused(call(connector, "journal_get_equity", {"broker": "test", "account": "NOPE"}))


def test_breakdowns_and_mistake_costs_through_the_connector(api, connector):
    a_trade(api)
    shown = ok(call(connector, "journal_get_breakdowns", {"direction": "long"}))
    assert shown["notice"] == NOTICE and shown["data"]["filter"]["direction"] == "long"
    assert set(shown["data"]["groups"]) == {"setup", "sector", "direction", "weekday", "holding"}
    costs = ok(call(connector, "journal_get_mistake_costs", {"from_date": "2024-01-01"}))
    assert {"overall", "byRule", "byTag", "plans"} <= set(costs["data"])
    refused(call(connector, "journal_get_breakdowns", {"direction": "sideways"}))
    refused(
        call(
            connector,
            "journal_get_mistake_costs",
            {"from_date": "2024-02-01", "to_date": "2024-01-01"},
        )
    )


def test_bars_and_exit_quality_through_the_connector(api, connector):
    a_trade(api)
    add(api, "sell", 10, 55, day=5)  # closed: its bars are needed
    needed = ok(call(connector, "journal_list_bars_needed", {}))
    assert needed["notice"] == NOTICE and needed["data"]["more"] is False
    sent = ok(call(connector, "journal_upload_bars", {"bars": {"bars": [BAR]}}))
    assert sent == {"added": 1, "updated": 0, "unchanged": 0}
    again = ok(call(connector, "journal_upload_bars", {"bars": {"bars": [BAR]}}))
    assert again["unchanged"] == 1
    refused(call(connector, "journal_upload_bars", {"bars": {"bars": [BAR | {"high": "8"}]}}))
    # the bars it asked for, sent back, are read by exit quality
    wanted = needed["data"]["ranges"]
    assert wanted and wanted[0]["symbol"] == "AAA"
    sent = [BAR | {"day": d} for d in _days(wanted[0]["from"], wanted[0]["to"])]
    assert ok(call(connector, "journal_upload_bars", {"bars": {"bars": sent}}))["added"] >= 1
    quality = ok(call(connector, "journal_get_exit_quality", {"direction": "long"}))
    assert quality["notice"] == NOTICE
    assert quality["data"]["trades"][0]["best"]["state"] == "ok"
    assert quality["data"]["counts"]["trades"] == 1
    refused(call(connector, "journal_get_exit_quality", {"direction": "sideways"}))


def _days(start, end):
    from datetime import date, timedelta

    from app.calendar import is_trading_day

    day, last = date.fromisoformat(start), date.fromisoformat(end)
    while day <= last:
        if is_trading_day(day):
            yield day.isoformat()
        day += timedelta(days=1)


def test_ready_plans_through_the_connector(api, connector, db, value):  # noqa: F811
    """PLAN-P1-002: the agent asks for the ready list the same way."""
    from datetime import timedelta

    from sqlalchemy import update

    from app.models import now
    from app.plans.models import Plan
    from tests.plans.helpers import new_plan

    ready, waiting = new_plan(api)["id"], new_plan(api, symbol="bbb")["id"]
    db.execute(
        update(Plan)
        .where(Plan.id == ready)
        .values(identified_at=now() - timedelta(days=1, hours=1))
    )
    db.commit()
    shown = ok(call(connector, "journal_list_plans", {"ready": True}))
    assert shown["notice"] == NOTICE and [p["id"] for p in shown["data"]] == [ready]
    every = ok(call(connector, "journal_list_plans", {}))
    assert {p["id"] for p in every["data"]} == {ready, waiting}
