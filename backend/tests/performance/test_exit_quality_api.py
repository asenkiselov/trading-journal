"""Phase 10c Task 4: GET /api/statistics/exit-quality (PERF-P1-002). All figures made up."""

import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D
from zoneinfo import ZoneInfo

from app.bars import needed
from app.calendar import is_trading_day
from tests.performance.helpers import round_trip, typed


def days_from(start, count):
    day, found = start, []
    while len(found) < count:
        if is_trading_day(day):
            found.append(day)
        day += timedelta(days=1)
    return found


def bar(day, symbol="AAA", low="99", high="112", close="105"):
    return {"symbol": symbol, "day": day.isoformat(), "open": close, "high": high, "low": low,
            "close": close}  # fmt: skip


def read(api, **params):
    response = api.get("/api/statistics/exit-quality", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_closed_trades_with_their_figures(api):
    round_trip(api, "AAA", "100", "110", 4)  # long, 2024-03-04 to 2024-03-05
    typed(api, "OPEN", "buy", "10", 6)  # open: never listed
    sent = [bar(d) for d in days_from(date(2024, 3, 4), 12)]
    assert api.post("/api/bars", json={"bars": sent}).status_code == 200
    shown = read(api)
    (trade,) = shown["trades"]
    assert (trade["symbol"], trade["direction"], trade["exitDate"]) == ("AAA", "long", "2024-03-05")
    assert trade["best"]["price"] == "112" and trade["worst"]["price"] == "99"
    assert trade["after"]["price"] == "105" and trade["after"]["move"] == "-5"
    # no confirmed stop: no R
    assert trade["best"]["r"] is None
    assert shown["counts"] == {"trades": 1, "withData": 1, "noData": 0, "notYet": 0}
    assert "provisional" in shown


def test_missing_bars_are_counted_not_guessed(api):
    round_trip(api, "AAA", "100", "110", 4)
    shown = read(api)
    assert shown["trades"][0]["best"] == {"state": "no_data"}
    assert shown["counts"]["noData"] == 1


def test_filters_by_exit_date_and_direction(api):
    round_trip(api, "AAA", "100", "110", 4)
    round_trip(api, "BBB", "100", "110", 11)
    assert [t["symbol"] for t in read(api, **{"from": "2024-03-10"})["trades"]] == ["BBB"]
    assert read(api, direction="short")["trades"] == []


def send(client, *bars):
    response = client.post("/api/bars", json={"bars": list(bars)})
    assert response.status_code == 200, response.text


def test_another_traders_bars_are_never_read(api, other_api):
    round_trip(api, "AAA", "100", "110", 4)
    send(other_api, *[bar(d) for d in days_from(date(2024, 3, 4), 12)])
    assert read(api)["trades"][0]["best"] == {"state": "no_data"}


def complete(api, symbol, stop):
    """A setup and a confirmed stop, so the trade counts for R."""
    setup = api.post("/api/setups", json={"name": f"Made-up {symbol}"}).json()["id"]
    trade = next(t for t in api.get("/api/trades").json()["items"] if t["symbol"] == symbol)
    assert api.patch(f"/api/trades/{trade['id']}", json={"setupId": setup}).status_code == 200
    detail = api.get(f"/api/trades/{trade['id']}").json()
    url = f"/api/tranches/{detail['tranches'][0]['id']}/stops"
    assert api.post(url, json={"price": stop}).status_code == 201
    return setup


def test_r_for_a_trade_with_a_confirmed_stop_and_the_setup_filter(api):
    round_trip(api, "AAA", "100", "110", 4)
    round_trip(api, "BBB", "100", "110", 4)
    setup = complete(api, "AAA", "95")  # 10 shares x 5 = 50 at risk
    send(api, *[bar(d, s) for s in ("AAA", "BBB") for d in days_from(date(2024, 3, 4), 12)])
    picked = read(api, setupId=setup)
    (trade,) = picked["trades"]
    assert trade["symbol"] == "AAA" and trade["countsForR"] is True
    # best 112 is 12 above the entry: 12 x 10 / 50
    assert (trade["best"]["move"], trade["best"]["r"]) == ("12", "2.4")
    assert picked["filter"]["setupId"] == setup


def test_a_short_with_partial_exits(api):
    # short 20 at 100 on the 4th; cover 10 at 95 on the 5th and 10 at 90 on the 6th: average 92.5
    typed(api, "SHO", "sell", "100", 4, quantity="20")
    typed(api, "SHO", "buy", "95", 5)
    typed(api, "SHO", "buy", "90", 6)
    days = days_from(date(2024, 3, 4), 13)
    send(api, *[bar(d, "SHO", low="88", high="103", close="96") for d in days])
    (trade,) = read(api)["trades"]
    assert (trade["direction"], trade["exitDate"]) == ("short", "2024-03-06")
    assert (trade["best"]["price"], trade["best"]["move"]) == ("88", "12")
    assert (trade["worst"]["price"], trade["worst"]["move"]) == ("103", "-3")
    # 96 ten days after covering at 92.5 on average: 3.5 against the short
    assert (trade["after"]["move"], trade["afterDate"]) == ("-3.5", "2024-03-20")


def test_a_late_tenth_day_and_a_split_seen_after_the_exit(api, monkeypatch):
    round_trip(api, "AAA", "100", "110", 4)
    days = days_from(date(2024, 3, 4), 12)
    send(api, *[bar(d) for d in days[:-1]], bar(days[-1], low="40", high="60", close="50"))
    shown = read(api)
    assert shown["trades"][0]["splitCheck"] is True
    ny = ZoneInfo("America/New_York")
    monkeypatch.setattr(needed, "now", lambda: datetime(2024, 3, 18, 17, 0, tzinfo=ny))
    later = read(api)
    assert later["trades"][0]["after"] == {"state": "not_yet"}
    assert later["counts"]["notYet"] == 1 and later["after"]["notYet"] == 1


def test_voided_and_other_owners_trades_are_never_shown(api, other_api):
    round_trip(api, "AAA", "100", "110", 4)
    trade = api.get("/api/trades").json()["items"][0]
    assert (
        api.post(f"/api/trades/{trade['id']}/void", json={"reason": "made up"}).status_code == 200
    )
    round_trip(other_api, "BOB", "100", "110", 4)
    assert read(api)["trades"] == []
    assert [t["symbol"] for t in read(other_api)["trades"]] == ["BOB"]


def test_a_thousand_trades_answer_quickly(api, db, ann):
    from app.bars.models import PriceBar
    from app.journal.models import FillRecord as Fill
    from app.journal.rebuild import rebuild

    symbols = [f"S{n}" for n in range(50)]
    # one trade a trading day, entered and exited the same day, as synced fills are
    for i, traded in enumerate(days_from(date(2022, 1, 3), 1000)):
        day = datetime(traded.year, traded.month, traded.day, 15, tzinfo=UTC)
        for side, price, hours in (("buy", 10, 0), ("sell", 11 if i % 3 else 9, 1)):
            db.add(Fill(
                owner_id=ann.id, broker="test", account="A1", symbol=symbols[i % 50],
                instrument_type="STK", side=side, quantity=D(10), price=D(price),
                commission=D(0), executed_at=day + timedelta(hours=hours),
                execution_ref=f"q{i}-{side}", source="synced",
            ))  # fmt: skip
    db.flush()
    for symbol in symbols:
        rebuild(db, ann.id, "test", "A1", symbol)
    for symbol in symbols:
        for day in days_from(date(2022, 1, 3), 1015):
            db.add(PriceBar(owner_id=ann.id, symbol=symbol, day=day, open=D(10), high=D(12),
                            low=D(9), close=D(11), author="made-up"))  # fmt: skip
    db.commit()
    began = time.perf_counter()
    shown = read(api)
    took = time.perf_counter() - began
    assert took < 2, took
    assert len(shown["trades"]) == 1000
    # the time was spent on trades that read their bars, not on trades skipped for lack of them
    assert shown["counts"]["withData"] >= 990, shown["counts"]
