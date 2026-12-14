"""RUL-P0-016 and 020: banned tickers, and one sector per ticker. All made up."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.rules.bans import banned_by
from app.rules.models import TickerBan
from app.sync.run import today
from tests.journal.helpers import add as add_fill

SAVED = datetime(2024, 3, 4, 17, 0, tzinfo=UTC)  # noon in New York


def ban(**over):
    values = {
        "symbol": "AAA",
        "from_date": date(2024, 3, 4),
        "until_date": date(2024, 3, 8),
        "saved_at": SAVED,
        "ended_at": None,
    }
    return TickerBan(**(values | over))


def hit(entered, *bans, symbol="AAA"):
    return banned_by(bans or [ban()], symbol, entered) is not None


def test_an_entry_inside_the_period_is_banned():
    assert hit(SAVED + timedelta(hours=1))
    assert hit(datetime(2024, 3, 9, 4, 59, tzinfo=UTC))  # still the 8th in New York
    assert not hit(datetime(2024, 3, 9, 5, 1, tzinfo=UTC))  # the 9th: it expired by itself
    assert not hit(SAVED + timedelta(hours=1), symbol="BBB")
    assert not hit(SAVED + timedelta(hours=1), ban(from_date=date(2024, 3, 5)))


def test_it_judges_only_entries_made_after_it_was_saved():
    assert not hit(SAVED - timedelta(hours=1))
    assert not hit(SAVED)


def test_ending_early_keeps_earlier_judgements():
    ended = ban(ended_at=SAVED + timedelta(days=1))
    assert hit(SAVED + timedelta(hours=23), ended)
    assert not hit(SAVED + timedelta(hours=25), ended)


def test_a_ticker_is_the_same_in_small_letters():
    assert hit(SAVED + timedelta(hours=1), symbol="aaa")


@pytest.mark.parametrize("typed", ["BRK.B", "BRK B", "BRK-B", "BRK  B", "BRK/B"])
def test_a_ticker_is_the_same_however_its_class_is_written(typed):
    assert hit(SAVED + timedelta(hours=1), ban(symbol=typed), symbol="BRK B")
    assert not hit(SAVED + timedelta(hours=1), ban(symbol=typed), symbol="BRKB")


def days(first, last):
    return {
        "fromDate": (today() + timedelta(days=first)).isoformat(),
        "untilDate": (today() + timedelta(days=last)).isoformat(),
    }


@pytest.fixture
def put(api):
    def put(first=0, last=5, status=201, **more):
        body = {"symbol": "aaa", "reason": "made up"} | days(first, last) | more
        response = api.post("/api/rules/bans", json=body)
        assert response.status_code == status, response.text
        return response.json()

    return put


def test_add_a_ban(api, put):
    (found,) = put()["bans"]
    assert (found["symbol"], found["reason"], found["status"]) == ("AAA", "made up", "current")
    assert found["endedAt"] is None
    assert put(first=2)["bans"][0]["status"] == "upcoming"
    assert api.get("/api/rules").json()["bans"][1]["id"] == found["id"]  # newest first


def test_refused_bans(api, put):
    put(first=3, last=2, status=422)  # ends before it starts
    put(first=-1, status=422)  # backdated
    put(reason="  ", status=422)
    for symbol in (" ", "$AAA", "NYSE:AAA", "AA\nA", "AA\u200bA", "\u00df" * 40, "A" * 41, "."):
        put(symbol=symbol, status=422)
    put(savedAt="2020-01-01T00:00:00Z", status=422)
    assert api.get("/api/rules").json()["bans"] == []


def test_end_a_ban_once(api, put, db):
    ban_id = put()["bans"][0]["id"]
    (found,) = api.post(f"/api/rules/bans/{ban_id}/end").json()["bans"]
    assert found["status"] == "ended" and found["endedAt"]
    assert api.post(f"/api/rules/bans/{ban_id}/end").status_code == 409
    row = db.scalar(select(TickerBan))
    assert (row.until_date, row.reason) == (today() + timedelta(days=5), "made up")


def test_an_expired_ban_is_ended_and_cannot_be_ended_again(api, put, db):
    ban_id = put()["bans"][0]["id"]
    row = db.scalar(select(TickerBan))
    row.from_date = row.until_date = today() - timedelta(days=1)
    db.commit()
    assert api.get("/api/rules").json()["bans"][0]["status"] == "ended"
    assert api.post(f"/api/rules/bans/{ban_id}/end").status_code == 409


def sector(api, symbol, name, status=200):
    response = api.put("/api/rules/sectors", json={"symbol": symbol, "sector": name})
    assert response.status_code == status, response.text
    return response.json().get("sectors")


def test_every_traded_ticker_is_listed_with_one_sector(api):
    add_fill(api, "buy", 10, 50, symbol="BBB")
    add_fill(api, "buy", 10, 50, symbol="AAA")
    assert api.get("/api/rules").json()["sectors"] == [
        {"symbol": "AAA", "sector": None},
        {"symbol": "BBB", "sector": None},
    ]
    sector(api, "aaa", " Energy ")
    assert sector(api, "AAA", "Retail")[0] == {"symbol": "AAA", "sector": "Retail"}
    assert sector(api, "AAA", "")[0] == {"symbol": "AAA", "sector": None}


def test_a_sector_finds_its_ticker_however_it_is_written(api):
    add_fill(api, "buy", 10, 50, symbol="AAA B")
    assert sector(api, "aaa.b", "Energy") == [{"symbol": "AAA B", "sector": "Energy"}]
    assert sector(api, "AAA B", "Retail") == [{"symbol": "AAA B", "sector": "Retail"}]


def test_a_sector_can_be_given_before_the_first_trade(api):
    assert sector(api, "CCC", "Energy") == [{"symbol": "CCC", "sector": "Energy"}]
    sector(api, "", "Energy", status=422)
    sector(api, "CCC", "x" * 61, status=422)


def test_bans_and_sectors_belong_to_one_owner(api, put, other_api, client):
    ban_id = put()["bans"][0]["id"]
    sector(api, "AAA", "Energy")
    theirs = other_api.get("/api/rules").json()
    assert (theirs["bans"], theirs["sectors"]) == ([], [])
    assert other_api.post(f"/api/rules/bans/{ban_id}/end").status_code == 404
    assert client.post("/api/rules/bans", json={}).status_code == 401
    assert client.put("/api/rules/sectors", json={}).status_code == 401
