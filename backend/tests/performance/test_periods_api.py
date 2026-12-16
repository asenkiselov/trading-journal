"""Task 4: weekly, monthly and equity reads (PERF-P0-005, 006, 010; D9b-1 to D9b-4). Made up."""

import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D

import pytest

from app.sync.run import today
from tests.performance.helpers import round_trip, typed
from tests.plans.helpers import value_of


def read(api, view, status=200, **params):
    response = api.get(f"/api/statistics/{view}", params=params)
    assert response.status_code == status, response.text
    return response.json()


def four_trades(api):
    round_trip(api, "AAA", "10", "13", 4)  # +30, exits Tue 5 March
    round_trip(api, "BBB", "10", "11", 6)  # +10, exits Thu 7 March
    round_trip(api, "CCC", "10", "9", 8)  # -10, exits Sat 9 March: still the week of the 4th
    round_trip(api, "DDD", "10", "10", 11)  # break even, exits Tue 12 March
    typed(api, "EEE", "buy", "10", 13)  # open


def by(rows, key, name):
    return next(r for r in rows if r[key] == name)


def test_weeks_by_exit_date_with_empty_weeks_listed(api):
    four_trades(api)
    shown = read(api, "weekly")
    rows = shown["weeks"]
    monday = date.fromisoformat(rows[0]["week"])
    assert monday <= today() < monday + timedelta(days=7)
    assert rows[-1]["week"] == "2024-03-04"
    first = by(rows, "week", "2024-03-04")
    assert (first["trades"], first["wins"], first["losses"], first["net"]) == (3, 2, 1, "30.00")
    assert first["winRate"] == "0.6667"
    second = by(rows, "week", "2024-03-11")
    assert second["breakEven"] == 1 and second["winRate"] is None
    empty = by(rows, "week", "2024-03-18")
    assert empty["trades"] == 0 and empty["net"] == "0.00"
    assert sum(r["trades"] for r in rows) == 4
    assert shown["accounts"] == [{"broker": "test", "account": "A1"}]
    # the same provisional state, and reasons, as the summary
    summary = api.get("/api/statistics").json()["provisional"]
    assert shown["provisional"] == summary and summary["provisional"]


def test_filters_change_trades_and_keep_the_same_weeks(api):
    four_trades(api)
    every = read(api, "weekly")["weeks"]
    short = read(api, "weekly", direction="short")["weeks"]
    assert [r["week"] for r in short] == [r["week"] for r in every]
    assert sum(r["trades"] for r in short) == 0
    setup = api.post("/api/setups", json={"name": "Made-up setup"}).json()["id"]
    aaa = next(t for t in api.get("/api/trades").json()["items"] if t["symbol"] == "AAA")
    assert api.patch(f"/api/trades/{aaa['id']}", json={"setupId": setup}).status_code == 200
    picked = read(api, "monthly", setupId=setup)["months"]
    assert by(picked, "month", "2024-03")["net"] == "30.00"


def test_months_with_balances_that_add_up(api, db, ann):
    four_trades(api)
    value_of(db, ann, total="10000", day=date(2024, 2, 29))
    value_of(db, ann, total="11100.40", day=date(2024, 3, 29))
    body = {"broker": "test", "account": "A1", "kind": "deposit", "day": "2024-03-01",
            "amount": "1000"}  # fmt: skip
    assert api.post("/api/account/cash", json=body).status_code == 201
    shown = read(api, "monthly")
    assert shown["balancesFor"] == {"broker": "test", "account": "A1"}
    march = by(shown["months"], "month", "2024-03")
    assert march["trades"] == 4 and march["net"] == "30.00"
    assert march["averageR"] == {"average": None, "counted": 0, "of": 4}
    assert march["balance"] == {
        "start": "10000.00", "end": "11100.40", "endDate": "2024-03-29", "tradeNet": "30.00",
        "deposits": "1000.00", "withdrawals": "0.00", "other": "70.40", "notYetValued": None,
    }  # fmt: skip
    feb = by(shown["months"], "month", "2024-02")
    assert feb["trades"] == 0 and feb["balance"]["end"] == "10000.00"
    assert feb["balance"]["start"] is None and feb["balance"]["other"] is None


def test_balances_never_follow_the_trade_filters(api, db, ann):
    four_trades(api)
    value_of(db, ann, total="10000", day=date(2024, 2, 29))
    value_of(db, ann, total="10030", day=date(2024, 3, 29))
    march = by(read(api, "monthly", direction="short")["months"], "month", "2024-03")
    assert march["trades"] == 0 and march["net"] == "0.00"
    assert march["balance"]["tradeNet"] == "30.00" and march["balance"]["other"] == "0.00"


def test_with_several_accounts_balances_need_one_named(api, db, ann):
    four_trades(api)
    value_of(db, ann, total="5000", account="B2", day=date(2024, 3, 29))
    shown = read(api, "monthly")
    assert shown["balancesFor"] is None
    assert {(a["broker"], a["account"]) for a in shown["accounts"]} == {
        ("test", "A1"), ("test", "B2"),
    }  # fmt: skip
    assert all(m["balance"] is None for m in shown["months"])
    named = read(api, "monthly", broker="test", account="B2")
    assert named["balancesFor"] == {"broker": "test", "account": "B2"}
    march = by(named["months"], "month", "2024-03")
    # the trades are all in A1, so B2's month has none
    assert march["trades"] == 0 and march["balance"]["end"] == "5000.00"
    assert march["balance"]["tradeNet"] == "0.00"


def test_each_accounts_balance_counts_only_its_own_trades(api, db, ann):
    four_trades(api)  # A1: +30 in March
    body = {"broker": "test", "account": "B2", "symbol": "FFF", "quantity": "10",
            "commission": "0"}  # fmt: skip
    for side, price, day in (("buy", "10", 4), ("sell", "15", 5)):  # B2: +50
        at = {"side": side, "price": price, "executedAt": f"2024-03-{day:02}T15:00:00Z"}
        assert api.post("/api/fills", json=body | at).status_code == 201
    for account, total in (("A1", "1000"), ("B2", "2000")):
        value_of(db, ann, total=total, account=account, day=date(2024, 2, 29))
        value_of(db, ann, total=total, account=account, day=date(2024, 3, 29))
    for account, net, trades in (("A1", "30.00", 4), ("B2", "50.00", 1)):
        shown = read(api, "monthly", broker="test", account=account)["months"]
        march = by(shown, "month", "2024-03")
        assert march["trades"] == trades and march["balance"]["tradeNet"] == net


def test_bad_or_unknown_accounts_are_refused(api):
    four_trades(api)
    for view in ("weekly", "monthly", "equity"):
        problem = read(api, view, 422, broker="test")
        assert problem["detail"][0]["loc"] == ["query", "account"]
        read(api, view, 404, broker="test", account="NOPE")
    read(api, "weekly", 422, direction="sideways")
    read(api, "monthly", 422, setupId="not-a-uuid")


def test_equity_per_account_with_drawdown(api, db, ann):
    body = {"broker": "test", "account": "A1", "kind": "deposit", "day": "2024-03-01",
            "amount": "1000"}  # fmt: skip
    assert api.post("/api/account/cash", json=body).status_code == 201
    for day, total in ((1, "1000"), (4, "1100"), (5, "990"), (6, "1210")):
        value_of(db, ann, total=total, day=date(2024, 3, day))
    shown = read(api, "equity")
    (account,) = shown["accounts"]
    assert (account["broker"], account["account"]) == ("test", "A1")
    assert [p["value"] for p in account["points"]] == ["1000.00", "1100.00", "990.00", "1210.00"]
    assert account["points"][0]["flow"] == "1000.00"
    assert account["deepest"] == {"drawdown": "-0.1", "peak": "2024-03-04", "low": "2024-03-05"}
    assert read(api, "equity", broker="test", account="A1")["accounts"] == [account]
    # the same account-wide "approximate" as the summary's account figures
    summary = api.get("/api/statistics").json()["accounts"][0]
    assert account["approximate"] == summary["approximate"]
    assert "provisional" in shown


def test_another_users_figures_are_never_shown(api, other_api, db):
    from app.users import find_user

    round_trip(other_api, "ZZZ", "10", "20", 4)
    value_of(db, find_user(db, "bob"), total="777", day=date(2024, 3, 5))
    assert read(api, "weekly")["weeks"] == []
    assert read(api, "monthly")["months"] == [] and read(api, "monthly")["accounts"] == []
    assert read(api, "equity")["accounts"] == []
    read(api, "equity", 404, broker="test", account="A1")


@pytest.mark.parametrize("view", ["weekly", "monthly", "equity"])
def test_signed_out_is_refused(client, view):
    assert client.get(f"/api/statistics/{view}").status_code == 401


def test_a_thousand_trades_and_two_years_of_values_answer_quickly(api, db, ann):
    from app.journal.models import FillRecord as Fill
    from app.journal.rebuild import rebuild

    start = datetime(2022, 1, 3, 15, tzinfo=UTC)
    symbols = [f"S{n}" for n in range(50)]
    for i in range(1000):
        day = start + timedelta(days=i * 0.7)
        for side, price, hours in (("buy", 10, 0), ("sell", 11 if i % 3 else 9, 1)):
            db.add(Fill(
                owner_id=ann.id, broker="test", account="A1", symbol=symbols[i % 50],
                instrument_type="STK", side=side, quantity=D(10), price=D(price),
                commission=D(0), executed_at=day + timedelta(hours=hours),
                execution_ref=f"p{i}-{side}", source="synced",
            ))  # fmt: skip
    db.flush()
    for symbol in symbols:
        rebuild(db, ann.id, "test", "A1", symbol)
    for n in range(730):
        value_of_in_session(db, ann, D(10000 + n), date(2022, 1, 3) + timedelta(days=n))
    db.commit()
    for view in ("weekly", "monthly", "equity"):
        began = time.perf_counter()
        shown = read(api, view)
        took = time.perf_counter() - began
        assert took < 2, (view, took)
    assert sum(m["trades"] for m in read(api, "monthly")["months"]) == 1000
    assert len(shown["accounts"][0]["points"]) == 730


def value_of_in_session(db, owner, total, day):
    from app.sync.models import AccountValue

    db.add(AccountValue(
        owner_id=owner.id, broker="test", account="A1", currency="USD", total=total, cash=total,
        stock=0, day=day, reported_at=datetime.now(UTC),
    ))  # fmt: skip
