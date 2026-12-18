"""Phase 10c Task 2: uploading daily bars and asking which are needed (API-P1-001; D10c-1).

All tickers, prices and dates are made up.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.bars import needed
from app.bars.models import PriceBar
from app.calendar import is_trading_day
from tests.performance.helpers import round_trip, typed

NY = ZoneInfo("America/New_York")


def row(day="2026-06-01", symbol="made", close="101.25", **more):
    return {"symbol": symbol, "day": day, "open": "100", "high": "102", "low": "99.5",
            "close": close, "volume": 1000} | more  # fmt: skip


def send(client, *rows):
    return client.post("/api/bars", json={"bars": list(rows)})


def test_the_same_upload_twice_changes_nothing(api, db):
    first = send(api, row(), row("2026-06-02"))
    assert first.status_code == 200, first.text
    assert first.json() == {"added": 2, "updated": 0, "unchanged": 0}
    assert send(api, row(), row("2026-06-02")).json() == {"added": 0, "updated": 0, "unchanged": 2}
    assert send(api, row(close="101.30")).json() == {"added": 0, "updated": 1, "unchanged": 0}
    stored = db.scalars(select(PriceBar).order_by(PriceBar.day)).all()
    assert [(b.symbol, b.day.isoformat(), str(b.close)) for b in stored] == [
        ("MADE", "2026-06-01", "101.300000"),
        ("MADE", "2026-06-02", "101.250000"),
    ]
    assert {b.author for b in stored} == {"ann"}


@pytest.mark.parametrize(
    "bad, field",
    [
        (row(high="98"), "high"),
        (row(low="103"), "low"),
        (row(open="-1"), "open"),
        (row(open="0.0000004"), "open"),  # rounds to zero
        (row(close="0"), "close"),
        (row(day="2026-06-06"), "day"),  # a Saturday
        (row(day="2026-07-03"), "day"),  # the observed Independence Day holiday
        (row(day="2099-06-01"), "day"),  # a Monday that has not come
        (row(volume=-5), "volume"),
        (row(symbol="BAD SYMBOL!"), "symbol"),
        (row(extra="x"), "extra"),
    ],
)
def test_one_bad_row_saves_nothing(api, db, bad, field):
    response = send(api, row(), bad)
    assert response.status_code == 422, response.text
    locations = [e["loc"] for e in response.json()["detail"]]
    assert any(loc[:3] == ["body", "bars", 1] and field in loc for loc in locations), locations
    assert db.scalars(select(PriceBar)).all() == []


def test_a_day_twice_in_one_upload_is_refused(api, db):
    # "BRK.B" and "brk b" are the same ticker
    response = send(api, row(symbol="BRK.B"), row(symbol="brk b", close="101"))
    assert response.status_code == 422
    assert [e["loc"] for e in response.json()["detail"]] == [["body", "bars", 1, "day"]]
    assert db.scalars(select(PriceBar)).all() == []


def weekdays(count, start=date(2020, 1, 6)):
    day, found = start, []
    while len(found) < count:
        if is_trading_day(day):
            found.append(day.isoformat())
        day += timedelta(days=1)
    return found


def test_size_limits(api, db):
    assert send(api).status_code == 422
    # valid rows for two symbols, one over the limit
    days = weekdays(1001)
    many = [row(d) for d in days] + [row(d, symbol="OTHER") for d in days[:1000]]
    response = api.post("/api/bars", json={"bars": many})
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "too_long"
    assert db.scalars(select(PriceBar)).all() == []
    assert send(api, *many[:2000]).json()["added"] == 2000


def test_eight_places_are_rounded_to_the_six_kept(api):
    precise = row(open="101.12345678", high="102.12345678", low="99.5", close="101.12345678")
    assert send(api, precise).json()["added"] == 1
    assert send(api, precise).json() == {"added": 0, "updated": 0, "unchanged": 1}


def test_a_day_is_taken_only_after_its_close(api, monkeypatch):
    monkeypatch.setattr(needed, "now", lambda: datetime(2026, 6, 2, 15, 0, tzinfo=NY))
    response = send(api, row("2026-06-02"))
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "bars", 0, "day"]
    monkeypatch.setattr(needed, "now", lambda: datetime(2026, 6, 2, 16, 1, tzinfo=NY))
    assert send(api, row("2026-06-02")).status_code == 200


def test_owners_are_kept_apart(api, other_api, db):
    send(api, row())
    assert send(other_api, row(close="200", high="201")).json() == {
        "added": 1,
        "updated": 0,
        "unchanged": 0,
    }
    closes = sorted(str(b.close) for b in db.scalars(select(PriceBar)))
    assert closes == ["101.250000", "200.000000"]
    round_trip(other_api, "MADE", "100", "110", 4)
    # ann holds every day bob's trade wants; bob still needs them all
    assert send(api, *[row(d) for d in weekdays(12, date(2024, 3, 4))]).status_code == 200
    ranges = other_api.get("/api/bars/needed").json()["ranges"]
    assert ranges == [{"symbol": "MADE", "from": "2024-03-04", "to": "2024-03-19", "days": 12}]


def test_an_agent_may_upload_and_read_what_is_needed(agent, db):
    response = send(agent, row())
    assert response.status_code == 200, response.text
    assert db.scalar(select(PriceBar)).author.startswith("agent:")
    assert agent.get("/api/bars/needed").status_code == 200


def test_needed_follows_closed_trades(api):
    # long bought 2024-03-04, sold 2024-03-05; bars wanted to the 10th trading day after the exit
    round_trip(api, "MADE", "100", "110", 4)
    ranges = api.get("/api/bars/needed").json()["ranges"]
    assert ranges == [{"symbol": "MADE", "from": "2024-03-04", "to": "2024-03-19", "days": 12}]
    days = [(date(2024, 3, 4) + timedelta(days=i)).isoformat() for i in range(16)]
    held = [row(d, close="101") for d in days if date.fromisoformat(d).weekday() < 5]
    assert send(api, *held).status_code == 200
    assert api.get("/api/bars/needed").json() == {"ranges": [], "more": False}


def test_share_classes_match_trades_however_they_are_written(api):
    typed(api, "BRK B", "buy", "100", 4)
    typed(api, "BRK B", "sell", "110", 5)
    assert api.get("/api/bars/needed").json()["ranges"][0]["symbol"] == "BRK B"
    days = weekdays(12, date(2024, 3, 4))
    assert send(api, *[row(d, symbol="BRK.B") for d in days]).json()["added"] == 12
    assert api.get("/api/bars/needed").json() == {"ranges": [], "more": False}


def test_signed_out_is_refused(client):
    assert client.post("/api/bars", json={"bars": [row()]}).status_code == 401
    assert client.get("/api/bars/needed").status_code == 401
