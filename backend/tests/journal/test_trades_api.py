"""TRD-P0-005, 006, 010, 013, 015: reading trades and completing them."""

from fastapi.testclient import TestClient
from helpers import add, detail, trades

from app.main import create_app

ORIGIN = "http://127.0.0.1"


def setup(api, name="Breakout"):
    return api.post("/api/setups", json={"name": name}).json()["id"]


def open_long(api):
    add(api, "buy", 10, 50, day=4, commission="1", orderRef="o1")
    return trades(api)[0]["id"]


def stop_url(api, trade_id):
    return f"/api/tranches/{detail(api, trade_id)['tranches'][0]['id']}/stops"


def test_complete_a_trade_and_get_its_r(api):
    trade = open_long(api)
    add(api, "sell", 10, 56, day=6, commission="1")
    assert trades(api)[0]["needsReview"] and trades(api)[0]["r"] is None
    assert api.patch(f"/api/trades/{trade}", json={"setupId": setup(api)}).status_code == 200
    assert api.post(stop_url(api, trade), json={"price": "47"}).status_code == 201
    (item,) = trades(api)
    assert (item["status"], item["result"], item["needsReview"]) == ("closed", "win", False)
    assert (item["net"], item["risk"], item["r"], item["holdDays"]) == (
        "58.00",
        "30.00",
        "1.9333",
        2,
    )
    assert item["setup"]["name"] == "Breakout" and item["entryDate"] == "2024-03-04"


def test_no_plan_counts_as_complete_with_a_stop(api):
    trade = open_long(api)
    api.patch(f"/api/trades/{trade}", json={"noPlan": True})
    api.post(stop_url(api, trade), json={"price": "47"})
    assert not trades(api)[0]["needsReview"]


def test_stop_history_and_corrections(api):
    trade = open_long(api)
    url = stop_url(api, trade)
    wrong = api.post(url, json={"price": "51"})
    assert wrong.status_code == 422 and "below" in wrong.json()["detail"]
    correction = url.replace("/stops", "/stop-corrections")
    assert api.post(correction, json={"price": "46", "reason": "typo"}).status_code == 409
    assert api.post(url, json={"price": "47"}).json()["kind"] == "original"
    assert api.post(url, json={"price": "52"}).json()["kind"] == "move"  # trailing above entry
    tranche = detail(api, trade)["tranches"][0]
    assert (tranche["originalStop"], tranche["currentStop"]) == ("47", "52")
    assert api.post(correction, json={"price": "46"}).status_code == 422  # no reason
    assert api.post(correction, json={"price": "46", "reason": "typo"}).status_code == 201
    tranche = detail(api, trade)["tranches"][0]
    assert (tranche["originalStop"], tranche["currentStop"]) == ("46", "52")
    assert [s["kind"] for s in tranche["stops"]] == ["original", "move", "correction"]


def test_filters(api):
    open_long(api)
    add(api, "sell", 5, 20, day=8, symbol="BBB")
    add(api, "buy", 5, 18, day=9, symbol="BBB")

    def symbols(**p):
        return [t["symbol"] for t in trades(api, **p)]

    assert symbols(status="open") == ["AAA"]
    assert symbols(status="closed") == ["BBB"]
    assert symbols(direction="short") == ["BBB"]
    assert symbols(symbol="aaa") == ["AAA"]
    assert symbols(**{"from": "2024-03-05"}) == ["BBB"]
    assert symbols(to="2024-03-05") == ["AAA"]
    assert set(symbols(status="needs-review")) == {"AAA", "BBB"}
    api.patch(
        f"/api/trades/{trades(api, symbol='AAA')[0]['id']}", json={"setupId": (s := setup(api))}
    )
    assert symbols(setupId=s) == ["AAA"]


def test_other_instruments_are_listed_as_not_scored(api, db, ann):
    from datetime import UTC, datetime
    from decimal import Decimal

    from app.journal.models import FillRecord

    db.add(
        FillRecord(
            owner_id=ann.id,
            broker="test",
            account="A1",
            symbol="EUR.USD",
            instrument_type="CASH",
            side="buy",
            quantity=Decimal(100),
            price=Decimal("1.1"),
            commission=Decimal(0),
            executed_at=datetime(2024, 3, 4, tzinfo=UTC),
            execution_ref="fx1",
            source="synced",
        )
    )
    db.commit()
    response = api.get("/api/trades").json()
    assert response["items"] == [] and response["notScored"][0]["symbol"] == "EUR.USD"


def test_voiding_keeps_the_trade_and_frees_the_symbol(api):
    trade = open_long(api)
    assert api.post(f"/api/trades/{trade}/void", json={}).status_code == 422
    assert api.post(f"/api/trades/{trade}/void", json={"reason": "wrong"}).status_code == 200
    assert trades(api) == []
    voided = detail(api, trade)
    assert voided["status"] == "voided" and voided["voidReason"] == "wrong"
    assert len(voided["fills"]) == 1 and voided["quantity"] == "10"
    assert trades(api, status="voided")[0]["id"] == trade
    assert api.post(f"/api/trades/{trade}/void", json={"reason": "again"}).status_code == 409
    add(api, "buy", 1, 40, day=5)
    assert trades(api)[0]["quantity"] == "1"


def test_a_trade_sharing_a_fill_cannot_be_voided(api):
    open_long(api)
    add(api, "sell", 15, 55, day=6, confirmSplit=True)
    first = trades(api, status="closed")[0]["id"]
    response = api.post(f"/api/trades/{first}/void", json={"reason": "x"})
    assert response.status_code == 409


def test_another_user_sees_nothing(api, other_api):
    trade = open_long(api)
    tranche_url = stop_url(api, trade)
    setup_id = setup(api)
    assert trades(other_api) == []
    assert other_api.get(f"/api/trades/{trade}").status_code == 404
    assert other_api.patch(f"/api/trades/{trade}", json={"noPlan": True}).status_code == 404
    assert other_api.post(tranche_url, json={"price": "1"}).status_code == 404
    assert other_api.post(f"/api/trades/{trade}/void", json={"reason": "x"}).status_code == 404
    assert other_api.patch(f"/api/setups/{setup_id}", json={"name": "z"}).status_code == 404
    add(other_api, "buy", 1, 10)
    mine = trades(other_api)[0]["id"]
    response = other_api.patch(f"/api/trades/{mine}", json={"setupId": setup_id})
    assert response.status_code == 404


def test_signed_out_is_refused(live_settings, engine):
    client = TestClient(create_app(live_settings), base_url=ORIGIN)
    assert client.get("/api/trades").status_code == 401
    assert client.get("/api/setups").status_code == 401


def test_a_voided_stop_is_not_inherited_by_a_reused_order_number(api):
    trade = open_long(api)
    url = stop_url(api, trade)
    api.post(url, json={"price": "47"})
    api.post(f"/api/trades/{trade}/void", json={"reason": "wrong"})
    assert detail(api, trade)["tranches"][0]["originalStop"] == "47"
    assert api.post(url, json={"price": "46"}).status_code == 409
    add(api, "buy", 2, 30, day=8, orderRef="o1")
    fresh = trades(api)[0]["id"]
    assert detail(api, fresh)["tranches"][0]["originalStop"] is None


def test_an_extreme_r_does_not_break_the_list(api):
    add(api, "buy", "0.00000001", "1.00000001", day=4)
    trade = trades(api)[0]["id"]
    api.patch(f"/api/trades/{trade}", json={"noPlan": True})
    assert api.post(stop_url(api, trade), json={"price": "1"}).status_code == 201
    add(api, "sell", "0.00000001", "2", day=5, commission="-1000000000")
    assert api.get("/api/trades").status_code == 200
    assert api.get(f"/api/trades/{trade}").status_code == 200


def test_only_a_choice_for_that_entry_settles_disagreeing_stops(api):
    add(api, "buy", 1, 50, day=4, orderRef="o1")
    first = trades(api)[0]["id"]
    api.post(stop_url(api, first), json={"price": "40"})
    add(api, "sell", 1, 55, day=5)
    add(api, "buy", 1, 50, day=8, orderRef="o1")
    second = trades(api, status="open")[0]["id"]
    api.post(stop_url(api, second), json={"price": "41"})
    # a missed buy shows the position never went flat, so the two entries are one
    add(api, "buy", 1, 50, orderRef="o0", executedAt="2024-03-04T16:00:00Z")
    (merged,) = trades(api)
    shared, extra = (t["id"] for t in detail(api, merged["id"])["tranches"])
    stops = lambda tranche, what="stops": f"/api/tranches/{tranche}/{what}"  # noqa: E731
    flagged = lambda: "stops" in (trades(api)[0]["conflict"] or {})  # noqa: E731
    assert flagged()
    assert api.post(stops(shared), json={"price": "45"}).json()["kind"] == "move"
    assert flagged()
    assert api.post(stops(extra), json={"price": "44"}).json()["kind"] == "original"
    assert flagged()
    correction = {"price": "40", "reason": "this one was right"}
    api.post(stops(shared, "stop-corrections"), json=correction)
    assert not flagged()


def typed(api, symbol, side, price, day, quantity="10", commission="0"):
    body = {
        "broker": "test",
        "account": "A1",
        "symbol": symbol,
        "side": side,
        "quantity": quantity,
        "price": price,
        "commission": commission,
        "executedAt": f"2024-03-{day:02}T15:00:00Z",
    }
    assert api.post("/api/fills", json=body).status_code == 201


def round_trip(api, symbol, entry, exit_price, day, commission="0"):
    typed(api, symbol, "buy", entry, day, commission=commission)
    typed(api, symbol, "sell", exit_price, day + 1, commission=commission)


def test_listed_trades_carry_cost_net_percent_and_notes(api):
    """TRD-P0-015"""
    round_trip(api, "AAA", "50", "55", 4, commission="1")
    (item,) = api.get("/api/trades").json()["items"]
    assert (item["cost"], item["netPercent"], item["notes"]) == ("500.00", "0.096", "")


def test_totals_cover_the_closed_trades_listed(api):
    """PERF-P0-003, TRD-P0-008"""
    round_trip(api, "AAA", "10", "13", 4)  # +30
    round_trip(api, "BBB", "10", "11", 6)  # +10
    round_trip(api, "CCC", "10", "9", 8)  # -10
    round_trip(api, "DDD", "10", "10", 11)  # break even
    typed(api, "EEE", "buy", "10", 13)  # open: in no total
    totals = api.get("/api/trades").json()["totals"]
    # 2 wins and 1 loss; average winner 20 against average loser 10
    assert totals == {"closed": 4, "net": "30.00", "winRate": "0.6667", "winLossRatio": "2"}
    filtered = api.get("/api/trades", params={"symbol": "BBB"}).json()["totals"]
    assert filtered == {"closed": 1, "net": "10.00", "winRate": "1", "winLossRatio": None}


def test_totals_with_nothing_to_count(api):
    totals = api.get("/api/trades").json()["totals"]
    assert totals == {"closed": 0, "net": "0.00", "winRate": None, "winLossRatio": None}


def test_a_voided_trade_is_in_no_total(api):
    """TRD-P0-013"""
    round_trip(api, "AAA", "10", "13", 4)
    (item,) = api.get("/api/trades").json()["items"]
    api.post(f"/api/trades/{item['id']}/void", json={"reason": "typed twice"})
    listed = api.get("/api/trades", params={"status": "voided"}).json()
    assert len(listed["items"]) == 1 and listed["totals"]["closed"] == 0
