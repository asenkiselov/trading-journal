"""TRD-P0-011, 012: fills added by hand and corrections to synced ones."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from helpers import add, body, detail, trades

from app.journal.models import FillRecord
from app.journal.rebuild import rebuild


@pytest.fixture
def synced(db, ann):
    record = FillRecord(
        owner_id=ann.id,
        broker="test",
        account="A1",
        symbol="AAA",
        instrument_type="STK",
        side="buy",
        quantity=Decimal(10),
        price=Decimal(50),
        commission=Decimal(1),
        executed_at=datetime(2024, 3, 4, 15, tzinfo=UTC),
        execution_ref="e1",
        source="synced",
    )
    db.add(record)
    db.flush()
    rebuild(db, ann.id, "test", "A1", "AAA")
    db.commit()
    return str(record.id)


def test_a_manual_fill_is_marked(api):
    add(api, "buy", 10, 50)
    trade = trades(api)[0]["id"]
    assert detail(api, trade)["fills"][0]["source"] == "manual"


@pytest.mark.parametrize(
    "change",
    [
        {"quantity": 10},
        {"price": 50.5},
        {"quantity": "0"},
        {"price": "-1"},
        {"price": "1.123456789"},
        {"price": "1" + "0" * 20},
        {"price": "NaN"},
        {"symbol": "A;DROP"},
        {"account": "a b"},
        {"side": "hold"},
        {"instrumentType": "OPT"},
        {"executedAt": "2024-03-04T15:00:00"},
        {"executedAt": "2099-01-01T00:00:00Z"},
        {"orderRef": "x" * 81},
        {"unknown": 1},
    ],
)
def test_bad_values_are_refused(api, change):
    assert api.post("/api/fills", json=body("buy", 10, 50) | change).status_code == 422


def test_a_likely_duplicate_needs_confirmation(api, synced):
    response = api.post("/api/fills", json=body("buy", 10, 50))
    assert response.status_code == 409 and response.json()["detail"]["code"] == "duplicate"
    add(api, "buy", 10, 50, confirmDuplicate=True)
    assert trades(api)[0]["quantity"] == "20"


def test_a_flip_needs_confirmation_and_shows_the_split(api, synced):
    response = api.post("/api/fills", json=body("sell", 15, 55, day=6))
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "split"
    assert [(p["direction"], p["quantity"]) for p in detail["parts"]] == [
        ("long", "10"),
        ("short", "5"),
    ]
    assert len(trades(api)) == 1
    add(api, "sell", 15, 55, day=6, confirmSplit=True)
    assert len(trades(api)) == 2


def test_an_adjustment_keeps_the_original_and_changes_results(api, synced):
    url = f"/api/fills/{synced}/adjustments"
    assert api.post(url, json={"price": "51"}).status_code == 422  # no reason
    assert api.post(url, json={"reason": "nothing"}).status_code == 422
    assert api.post(url, json={"price": "51", "reason": "broker error"}).status_code == 201
    trade = trades(api)[0]
    assert trade["avgEntry"] == "51"
    fill = detail(api, trade["id"])["fills"][0]
    assert (fill["price"], fill["original"]["price"]) == ("51", "50")
    assert fill["adjustments"][0]["reason"] == "broker error"


def test_another_user_cannot_adjust_it(api, other_api, synced):
    url = f"/api/fills/{synced}/adjustments"
    assert other_api.post(url, json={"price": "1", "reason": "x"}).status_code == 404


def test_adding_a_fill_says_which_trade_holds_it(api):
    """TRD-P0-012: a fill that closes one trade and opens another names the new one."""

    def post(side, quantity, price, day, **more):
        payload = {
            "broker": "test",
            "account": "A1",
            "symbol": "FLIP",
            "side": side,
            "quantity": quantity,
            "price": price,
            "executedAt": f"2024-03-{day:02}T15:00:00Z",
            **more,
        }
        response = api.post("/api/fills", json=payload)
        assert response.status_code == 201, response.text
        return response.json()["tradeId"]

    first = post("buy", "10", "5", 4)
    assert post("sell", "5", "6", 5) == first
    second = post("sell", "8", "6", 6, confirmSplit=True)
    assert second != first
    assert api.get(f"/api/trades/{second}").json()["direction"] == "short"


def _typed(**over):
    return {
        "broker": "test",
        "account": "A1",
        "symbol": "TWICE",
        "side": "buy",
        "quantity": "10",
        "price": "5",
        "executedAt": "2024-03-04T15:00:00Z",
    } | over


def test_the_same_execution_typed_twice_needs_confirmation(api):
    """TRD-P0-012: a lost answer and a retry must not double the trade."""
    assert api.post("/api/fills", json=_typed()).status_code == 201
    again = api.post("/api/fills", json=_typed())
    assert again.status_code == 409 and again.json()["detail"]["code"] == "duplicate"
    assert "already typed" in again.json()["detail"]["message"]
    assert api.post("/api/fills", json=_typed(price="6")).status_code == 201
    assert api.post("/api/fills", json=_typed(confirmDuplicate=True)).status_code == 201


def test_a_split_of_an_earlier_execution_says_which(api):
    assert api.post("/api/fills", json=_typed()).status_code == 201
    later = _typed(side="sell", executedAt="2024-03-06T15:00:00Z")
    assert api.post("/api/fills", json=later).status_code == 201
    between = _typed(side="sell", quantity="5", executedAt="2024-03-05T15:00:00Z")
    refused = api.post("/api/fills", json=between).json()["detail"]
    assert refused["code"] == "split"
    assert "2024-03-06" in refused["message"] and "sell of 10" in refused["message"]
