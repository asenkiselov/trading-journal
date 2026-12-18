"""Phase 10c Task 3: the S&P 500 line in GET /api/statistics/equity (PERF-P1-001). Made up."""

from datetime import date

from tests.plans.helpers import value_of


def bar(day, close):
    return {"symbol": "SPY", "day": day, "open": close, "high": close, "low": close,
            "close": close}  # fmt: skip


def accounts(api):
    response = api.get("/api/statistics/equity")
    assert response.status_code == 200, response.text
    return response.json()["accounts"]


def test_each_point_has_the_sp_return_from_the_first_day(api, db, ann):
    value_of(db, ann, total="10000", day=date(2024, 3, 1))
    value_of(db, ann, total="10100", day=date(2024, 3, 4))
    value_of(db, ann, total="10050", day=date(2024, 3, 5))
    sent = [bar("2024-03-01", "500"), bar("2024-03-04", "505")]
    assert api.post("/api/bars", json={"bars": sent}).status_code == 200
    (account,) = accounts(api)
    assert [p["spReturn"] for p in account["points"]] == ["0", "0.01", "0.01"]
    assert account["benchmark"] == {"symbol": "SPY", "label": "S&P 500 (SPY)", "missingDays": 1}
    # nothing else changes
    assert [p["value"] for p in account["points"]] == ["10000.00", "10100.00", "10050.00"]


def test_no_spy_bars_is_no_data(api, db, ann, other_api):
    value_of(db, ann, total="10000", day=date(2024, 3, 1))
    # another trader's SPY bars are not ann's
    assert other_api.post("/api/bars", json={"bars": [bar("2024-03-01", "500")]}).status_code == 200
    (account,) = accounts(api)
    assert [p["spReturn"] for p in account["points"]] == [None]
    assert account["benchmark"]["missingDays"] == 1
    (point,) = account["points"]
    assert (point["value"], point["return"], point["drawdown"]) == ("10000.00", "0", "0")


def test_a_curve_starting_on_a_saturday_asks_for_fridays_bar(api, db, ann):
    value_of(db, ann, total="10000", day=date(2024, 3, 2))  # a Saturday
    value_of(db, ann, total="10100", day=date(2024, 3, 4))
    spy = [r for r in api.get("/api/bars/needed").json()["ranges"] if r["symbol"] == "SPY"]
    assert spy[0]["from"] == "2024-03-01"
    # sent in another spelling, it still reaches the line
    sent = [bar("2024-03-01", "500") | {"symbol": " spy "}, bar("2024-03-04", "510")]
    assert api.post("/api/bars", json={"bars": sent}).status_code == 200
    (account,) = accounts(api)
    assert [p["spReturn"] for p in account["points"]] == ["0", "0.02"]
    assert account["benchmark"]["missingDays"] == 0
