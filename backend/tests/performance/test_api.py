"""Tasks 2 and 3: GET /api/statistics (PERF-P0-001, 007, 009; D9a-1, 6, 7). Figures are made up."""

import time

import pytest

from tests.performance.helpers import round_trip, typed


def stats(api, status=200, **params):
    response = api.get("/api/statistics", params=params)
    assert response.status_code == status, response.text
    return response.json()


def cash(api, kind, amount, day="2024-03-01"):
    body = {"broker": "test", "account": "A1", "kind": kind, "day": day, "amount": amount}
    response = api.post("/api/account/cash", json=body)
    assert response.status_code == 201, response.text


def four_trades(api):
    round_trip(api, "AAA", "10", "13", 4)  # +30
    round_trip(api, "BBB", "10", "11", 6)  # +10
    round_trip(api, "CCC", "10", "9", 8)  # -10
    round_trip(api, "DDD", "10", "10", 11)  # break even
    typed(api, "EEE", "buy", "10", 13)  # open


def test_trade_figures_and_the_same_totals_as_the_list(api):
    four_trades(api)
    shown = stats(api)
    assert shown["trades"]["counts"] == {
        "closed": 4,
        "open": 1,
        "wins": 2,
        "losses": 1,
        "breakEven": 1,
    }
    listed = api.get("/api/trades").json()["totals"]
    assert listed["net"] == shown["trades"]["net"] == "30.00"
    assert listed["winRate"] == shown["trades"]["winRate"]
    assert listed["winLossRatio"] == shown["trades"]["winLossRatio"]
    # typed trades have no setup or confirmed stop yet, so none is scored for R
    assert shown["trades"]["r"]["all"] == {"average": None, "counted": 0, "of": 4}
    assert shown["trades"]["r"]["leftOut"]["needsReview"] == 4


def test_a_trade_that_nets_under_a_cent_is_break_even(api):
    # 0.70 gross less 0.696 in commissions: 0.004, which shows as 0.00
    for side, price, day, commission in (("buy", "10", 4, "0.35"), ("sell", "10.07", 5, "0.346")):
        body = {
            "broker": "test",
            "account": "A1",
            "symbol": "AAA",
            "side": side,
            "quantity": "10",
            "price": price,
            "commission": commission,
            "executedAt": f"2024-03-{day:02}T15:00:00Z",
        }
        assert api.post("/api/fills", json=body).status_code == 201
    counts = stats(api)["trades"]["counts"]
    assert counts["breakEven"] == 1 and counts["wins"] == 0
    assert api.get("/api/trades").json()["items"][0]["result"] == "be"


def test_a_date_range_picks_closed_trades_by_exit_date(api):
    four_trades(api)
    # AAA exits on the 5th, BBB on the 7th, CCC on the 9th, DDD on the 12th
    shown = stats(api, **{"from": "2024-03-06", "to": "2024-03-09"})
    assert shown["trades"]["counts"]["closed"] == 2
    assert shown["trades"]["net"] == "0.00"
    # open trades are the ones open now, whatever the dates
    assert shown["trades"]["counts"]["open"] == 1
    assert shown["filter"] == {
        "from": "2024-03-06",
        "to": "2024-03-09",
        "setupId": None,
        "direction": None,
    }


def test_direction_and_setup_filters(api):
    four_trades(api)
    typed(api, "SSS", "sell", "20", 14)
    typed(api, "SSS", "buy", "18", 15)  # a short winning 20
    shorts = stats(api, direction="short")["trades"]
    assert shorts["counts"]["closed"] == 1 and shorts["net"] == "20.00"
    setup = api.post("/api/setups", json={"name": "Made-up setup"}).json()["id"]
    assert stats(api, setupId=setup)["trades"]["counts"]["closed"] == 0
    aaa = next(t for t in api.get("/api/trades").json()["items"] if t["symbol"] == "AAA")
    assert api.patch(f"/api/trades/{aaa['id']}", json={"setupId": setup}).status_code == 200
    with_setup = stats(api, setupId=setup)["trades"]
    assert with_setup["counts"]["closed"] == 1 and with_setup["net"] == "30.00"


@pytest.mark.parametrize(
    "params",
    [{"from": "yesterday"}, {"direction": "sideways"}, {"setupId": "x"}, {"to": "2024-13-01"}],
)
def test_bad_filters_name_the_field(api, params):
    detail = stats(api, status=422, **params)["detail"]
    assert detail and all("loc" in d for d in detail)


def test_a_range_ending_before_it_starts_is_refused(api):
    stats(api, status=422, **{"from": "2024-03-09", "to": "2024-03-01"})


def test_account_figures_are_unfiltered_and_count_trade_dates(api):
    cash(api, "deposit", "1000")
    cash(api, "deposit", "500", day="2024-03-02")
    cash(api, "withdrawal", "200", day="2024-03-03")
    four_trades(api)
    (account,) = stats(api, direction="short")["accounts"]
    assert account["unfiltered"] is True
    assert (account["broker"], account["account"]) == ("test", "A1")
    assert account["deposits"] == "1500.00" and account["withdrawals"] == "-200.00"
    assert account["netPutIn"] == "1300.00"
    assert account["firstTradeDate"] == "2024-03-04"
    assert account["lastTradeDate"] == "2024-03-13"
    for name in ("initialCapital", "result", "value", "return", "problems"):
        assert name in account


def test_not_provisional_without_warnings(api):
    assert stats(api)["provisional"] == {"provisional": False, "reasons": []}


def test_an_open_sync_warning_makes_the_figures_provisional(api, monkeypatch):
    import app.performance.api as route
    from app.sync.status import status as real

    def with_a_difference(db, owner_id, on):
        found = real(db, owner_id, on)
        found["warnings"]["positions"] = [{"symbol": "AAA"}]
        return found

    monkeypatch.setattr(route, "status", with_a_difference)
    shown = stats(api)["provisional"]
    assert shown == {"provisional": True, "reasons": ["1 position differs from the broker."]}


def test_every_warning_and_account_problem_is_named():
    from app.performance.api import _reasons

    sync = {
        "warnings": {
            "positions": [1, 2],
            "unassignedFees": [1],
            "possibleDuplicates": [1, 2, 3],
            "hiddenTrades": [1],
            "skipped": ["a", "b"],
            "token": {"rejected": True},
        }
    }
    accounts = [{"broker": "test", "account": "A1", "problems": ["No deposit was found."]}]
    assert _reasons(sync, accounts) == [
        "2 positions differ from the broker.",
        "1 borrow fee is not matched to a trade.",
        "3 fills may be typed twice.",
        "1 trade's fills no longer count.",
        "2 broker lines were skipped.",
        "The broker refused the token, so the last sync failed.",
        "test A1: No deposit was found.",
    ]
    quiet = {
        "warnings": {
            "positions": [],
            "unassignedFees": [],
            "possibleDuplicates": [],
            "hiddenTrades": [],
            "skipped": [],
            "token": {"daysLeft": 5},
        }
    }
    assert _reasons(quiet, [{"broker": "test", "account": "A1", "problems": []}]) == []


def test_another_users_trades_are_never_counted(api, other_api):
    round_trip(other_api, "ZZZ", "10", "20", 4)
    shown = stats(api)
    assert shown["trades"]["counts"]["closed"] == 0 and shown["accounts"] == []


def test_signed_out_is_refused(client):
    assert client.get("/api/statistics").status_code == 401


def test_a_thousand_trades_answer_in_under_two_seconds(api, db, ann):
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from app.journal.models import FillRecord as Fill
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
    db.commit()
    began = time.perf_counter()
    shown = stats(api)
    took = time.perf_counter() - began
    assert shown["trades"]["counts"]["closed"] == 1000
    assert shown["trades"]["counts"]["wins"] == 666
    assert took < 2, took
