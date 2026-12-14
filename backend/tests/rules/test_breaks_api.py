"""RUL-P0-017, 019: reading breaks and writing reasons."""

import uuid
from datetime import datetime

import pytest

from tests.journal.helpers import add, trades


@pytest.fixture
def broken(api, past_limits):
    """The second open position, the one that is too many."""
    past_limits(openPositions="1")
    add(api, "buy", 10, 50, day=4, symbol="AAA")
    add(api, "buy", 10, 50, day=5, symbol="BBB")
    (item,) = read(api)["items"]
    return item


def read(api, **params):
    response = api.get("/api/breaks", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def write(api, item, reason="made-up reason", status=200):
    response = api.put(f"/api/breaks/{item['id']}/reason", json={"reason": reason})
    assert response.status_code == status, response.text
    return response.json()


def void(api, symbol):
    (row,) = trades(api, symbol=symbol)
    assert api.post(f"/api/trades/{row['id']}/void", json={"reason": "x"}).status_code == 200


def test_a_break_shows_its_rule_limit_actual_value_time_and_trade(api, broken):
    (row,) = trades(api, symbol="BBB")
    assert {k: v for k, v in broken.items() if k not in ("id", "foundAt")} == {
        "tradeId": row["id"],
        "symbol": "BBB",
        "rule": "openPositions",
        "unit": "count",
        "limit": "1",
        "actual": "2",
        "tranche": None,
        "at": "2024-03-05T15:00:00+00:00",
        "state": "unexplained",
        "reason": None,
        "explainedAt": None,
        "explainedActual": None,
        "clearedAt": None,
    }


def test_the_answer_says_how_many_and_how_the_last_check_went(api, broken):
    answer = read(api, status="explained")
    assert answer["items"] == []
    assert answer["counts"] == {
        "unexplained": 1, "explained": 0, "cleared": 0, "retrospective": 0,
    }  # fmt: skip
    assert datetime.fromisoformat(answer["checkedAt"]) and answer["failedAt"] is None
    assert {u["symbol"] for u in answer["unknown"]} == {"AAA", "BBB"}  # no setup was chosen
    assert all(u["rules"] == ["noPlan", "noStop"] for u in answer["unknown"])


def test_before_anything_was_checked(api):
    answer = read(api)
    assert (answer["items"], answer["checkedAt"], answer["unknown"]) == ([], None, [])


def test_writing_a_reason_explains_the_break(api, broken):
    item = write(api, broken, "  took it too early ")
    assert (item["state"], item["reason"]) == ("explained", "took it too early")
    assert item["explainedAt"] and item["explainedActual"] == "2"
    assert read(api, status="unexplained")["items"] == []
    assert read(api, status="explained")["items"] == [item]


def test_rewording_keeps_the_time_of_the_first_reason(api, broken):
    first = write(api, broken, "one")
    add(api, "buy", 1, 50, day=3, symbol="CCC")
    (found,) = [i for i in read(api)["items"] if i["id"] == broken["id"]]
    assert (found["actual"], found["explainedActual"], found["reason"]) == ("3", "2", "one")
    second = write(api, broken, "two")
    assert second["explainedAt"] == first["explainedAt"]
    assert (second["reason"], second["explainedActual"]) == ("two", "3")


@pytest.mark.parametrize("reason", ["", "   ", "x" * 501, "a\x00b", None, 5])
def test_an_unusable_reason_is_refused(api, broken, reason):
    write(api, broken, reason, status=422)
    assert read(api)["items"][0]["state"] == "unexplained"


def test_each_break_is_in_one_state(api, broken, save):
    void(api, "BBB")
    (item,) = read(api)["items"]
    assert item["state"] == "cleared" and item["clearedAt"]
    assert read(api, status="cleared")["items"] == [item]
    assert sum(read(api)["counts"].values()) == 1
    write(api, item, status=409)


def test_a_break_from_before_the_first_limits_takes_no_reason(api, save):
    add(api, "buy", 10, 50)
    save(drawdown={"openPositions": "0"})
    (item,) = read(api, status="retrospective")["items"]
    write(api, item, status=409)
    assert read(api)["counts"]["unexplained"] == 0


def test_the_breaks_of_one_trade_newest_first(api, broken):
    add(api, "buy", 10, 50, day=6, symbol="CCC")
    assert [i["symbol"] for i in read(api)["items"]] == ["CCC", "BBB"]
    found = read(api, tradeId=broken["tradeId"])
    assert [i["symbol"] for i in found["items"]] == ["BBB"]
    assert found["counts"]["unexplained"] == 1
    assert read(api, tradeId=str(uuid.uuid4()))["items"] == []


def test_nothing_dismisses_a_break(client):
    routes = {
        (method, path)
        for path, operations in client.app.openapi()["paths"].items()
        for method in operations
        if path.startswith("/api/breaks")
    }
    assert routes == {("get", "/api/breaks"), ("put", "/api/breaks/{break_id}/reason")}


def test_only_the_owner_sees_and_explains(api, broken, other_api, client):
    assert read(other_api)["items"] == []
    assert read(other_api, tradeId=broken["tradeId"])["items"] == []
    write(other_api, broken, status=404)
    assert client.get("/api/breaks").status_code == 401
    assert client.put(f"/api/breaks/{broken['id']}/reason", json={"reason": "x"}).status_code == 401
    assert api.get("/api/breaks", params={"status": "dismissed"}).status_code == 422
