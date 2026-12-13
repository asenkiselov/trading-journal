"""Setting up and running sync without screens, and removing a fill entered twice."""

from datetime import date

from app.journal.models import StopEvent, TrancheRow
from app.sync.models import ConnectionRow
from tests.journal.helpers import add, detail, trades
from tests.sync.fixtures import report, statement, trade

CONNECTION = {"queryId": "55", "historyStart": "2024-03-01", "tokenExpires": "2025-03-01"}


def test_setting_up_a_connection(api, rows):
    assert api.get("/api/connections/ibkr").status_code == 404
    assert api.post("/api/sync").status_code == 404
    assert api.put("/api/connections/ibkr", json=CONNECTION).status_code == 200
    changed = CONNECTION | {"queryId": "66", "tokenExpires": None}
    assert api.put("/api/connections/ibkr", json=changed).status_code == 200
    (row,) = rows(ConnectionRow)
    assert (row.query_id, row.token_expires, row.history_start) == ("66", None, date(2024, 3, 1))
    assert api.get("/api/connections/ibkr").json() == changed
    asked = api.post("/api/sync")
    assert asked.status_code == 202 and asked.json()["at"]
    assert rows(ConnectionRow)[0].requested_at is not None
    assert api.get("/api/sync/status").json()["connected"] is True


def test_no_route_accepts_a_token(api):
    sent = api.put("/api/connections/ibkr", json=CONNECTION | {"token": "1" * 24})
    assert sent.status_code == 422 and "1111" not in sent.text


def test_bad_values_are_refused(api):
    for bad in ({"queryId": "abc"}, {"historyStart": "1900-01-01"}, {"historyStart": "2999-01-01"}):
        assert api.put("/api/connections/ibkr", json=CONNECTION | bad).status_code == 422, bad


def test_another_user_sees_nothing(api, other_api):
    api.put("/api/connections/ibkr", json=CONNECTION)
    assert other_api.get("/api/connections/ibkr").status_code == 404
    assert other_api.get("/api/sync/status").json()["connected"] is False


def manual(api, **more):
    more.setdefault("broker", "ibkr")
    more.setdefault("account", "U0000001")
    return add(api, "buy", 10, 5, **more)


def test_voiding_a_manual_fill_entered_twice_keeps_its_stop(api, ingest, rows):
    typed = manual(api)
    (shown,) = trades(api)
    tranche = detail(api, shown["id"])["tranches"][0]["id"]
    api.post(f"/api/tranches/{tranche}/stops", json={"price": "4"})
    api.patch(f"/api/trades/{shown['id']}", json={"notes": "mine"})
    ingest(report(statement(trades=[trade("e1", "BUY", 10, 5)])))
    assert trades(api)[0]["quantity"] == "20"

    answer = api.post(f"/api/fills/{typed}/void", json={"reason": "came from IBKR"})
    assert answer.status_code == 200, answer.text
    (after,) = trades(api)
    seen = detail(api, after["id"])
    assert (seen["quantity"], seen["notes"], seen["conflict"]) == ("10", "mine", None)
    (only,) = seen["tranches"]
    assert only["originalStop"] == "4"
    assert len(rows(StopEvent)) == 1 and len(rows(TrancheRow)) == 1


def test_only_manual_fills_can_be_voided(api, other_api, ingest):
    ingest(report(statement(trades=[trade("e1", "BUY", 10, 5)])))
    synced = detail(api, trades(api)[0]["id"])["fills"][0]["id"]
    assert api.post(f"/api/fills/{synced}/void", json={"reason": "x"}).status_code == 409
    typed = manual(api, symbol="BBB")
    assert other_api.post(f"/api/fills/{typed}/void", json={"reason": "x"}).status_code == 404
    assert api.post(f"/api/fills/{typed}/void", json={"reason": "x"}).status_code == 200
    assert api.post(f"/api/fills/{typed}/void", json={"reason": "x"}).status_code == 409


def test_a_trade_whose_fills_were_cancelled_is_not_found(api, ingest):
    ingest(report(statement(trades=[trade("e1", "BUY", 10, 5)])))
    (shown,) = trades(api)
    api.patch(f"/api/trades/{shown['id']}", json={"notes": "keep"})
    ingest(report(statement(), generated="20240305;060000"))
    assert trades(api) == []
    assert api.get(f"/api/trades/{shown['id']}").status_code == 404
    assert api.patch(f"/api/trades/{shown['id']}", json={"notes": "x"}).status_code == 404
    assert api.get("/api/sync/status").json()["warnings"]["hiddenTrades"][0]["notes"] == "keep"


def stop_on(api, **params):
    (shown,) = trades(api, **params)
    tranche = detail(api, shown["id"])["tranches"][0]["id"]
    api.post(f"/api/tranches/{tranche}/stops", json={"price": "4"})


def void(api, fill_id):
    assert api.post(f"/api/fills/{fill_id}/void", json={"reason": "x"}).status_code == 200


def test_the_stop_follows_when_ibkr_reports_the_fill_in_parts(api, ingest):
    typed = add(api, "buy", 30, 5, broker="ibkr", account="U0000001")
    stop_on(api)
    ingest(report(statement(trades=[trade(f"e{n}", "BUY", 10, 5, order="9") for n in range(3)])))
    void(api, typed)
    seen = detail(api, trades(api)[0]["id"])
    assert seen["quantity"] == "30" and seen["tranches"][0]["originalStop"] == "4"


def test_a_stop_that_cannot_follow_is_not_lost_silently(api, ingest):
    typed = add(api, "buy", 300, 5, broker="ibkr", account="U0000001")
    stop_on(api)
    ingest(report(statement(trades=[trade("e1", "BUY", 299, 5, order="9")])))
    void(api, typed)
    (after,) = trades(api)
    assert after["needsReview"] and after["conflict"]["stops"][0]["prices"] == ["4"]
