"""RUL-P1-001, 003 through the API."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.rules.models import BreakCheck, BreakRow
from app.sync.models import AccountValue, ConnectionRow, SyncRun
from app.sync.run import today
from tests.journal.helpers import add


def get(client, path):
    response = client.get(f"/api/rules/{path}")
    assert response.status_code == 200, response.text
    return response.json()


def buy(api, symbol="AAA", **more):
    at = datetime.now(UTC) - timedelta(seconds=1)
    return add(api, "buy", 10, 50, symbol=symbol, executedAt=at.isoformat(), **more)


@pytest.fixture
def value(db, ann):
    db.add(
        AccountValue(
            owner_id=ann.id, broker="ibkr", account="U1", currency="USD", total=10000, cash=10000,
            stock=0, day=today() - timedelta(days=1), reported_at=datetime.now(UTC),
        )
    )  # fmt: skip
    db.commit()


def test_signed_out_gets_nothing(client):
    for path in ("room", "progress"):
        assert client.get(f"/api/rules/{path}").status_code == 401


def test_the_room_as_the_screen_needs_it(api, past_limits, value):
    past_limits(openPositions="3", totalOpenRisk="0.7", lossPerDay="0.3")
    tranche = buy(api, broker="ibkr", account="U1")
    assert tranche
    found = get(api, "room")
    assert (found["limitsSet"], found["tier"], found["syncedAt"]) == (True, "drawdown", None)
    (account,) = found["accounts"]
    assert (account["broker"], account["account"], account["state"]) == ("ibkr", "U1", "unknown")
    items = {i["rule"]: i for i in account["items"]}
    assert items["openPositions"] == {
        "rule": "openPositions", "unit": "count", "limit": "3", "used": "1", "left": "2",
        "usedUsd": None, "leftUsd": None, "full": False, "missing": [],
    }  # fmt: skip
    assert items["lossPerDay"] | {"missing": 0} == {
        "rule": "lossPerDay", "unit": "percent", "limit": "0.3", "used": "0", "left": "0.3",
        "usedUsd": "0.00", "leftUsd": "30.00", "full": False, "missing": 0,
    }  # fmt: skip
    assert items["totalOpenRisk"]["missing"] == ["the stop of AAA is not set"]
    assert account["pauseUntil"] is None


def test_another_owner_changes_nothing(api, other_api, past_limits):
    past_limits(openPositions="3")
    before = get(other_api, "room"), get(other_api, "progress")
    buy(api)
    after = get(other_api, "room"), get(other_api, "progress")
    assert before[0]["accounts"] == after[0]["accounts"] == []
    assert after[0]["limitsSet"] is False
    assert before[1] == after[1]


def test_progress_follows_the_stored_breaks(api, past_limits, db, check_again):
    past_limits(openPositions="0")
    check_again()
    found = get(api, "progress")
    assert (
        found["days"]["days"] == (today() - date(2024, 1, 1)).days
    )  # saved on the evening of 1 January
    assert found["days"]["state"] == "met"
    assert found["results"] == {
        "trades": 0, "goalTrades": 20, "winRate": None, "ratio": None, "result": None, "goal": "1",
        "state": "not_met", "missing": [],
    }  # fmt: skip
    buy(api)
    found = get(api, "progress")["days"]
    assert (found["days"], found["since"], found["state"]) == (0, today().isoformat(), "not_met")


def test_progress_is_uncertain_when_the_checks_are(api, past_limits, db, ann, check_again):
    past_limits()
    assert get(api, "progress")["days"]["state"] == "uncertain"  # never checked
    check_again()
    assert get(api, "progress")["days"]["state"] == "met"
    db.get(BreakCheck, ann.id).failed_at = datetime.now(UTC)
    db.commit()
    assert get(api, "progress")["days"]["state"] == "uncertain"
    check_again()
    buy(api)  # its stop is not known yet
    found = get(api, "progress")["days"]
    assert db.scalars(select(BreakRow)).all() == []
    assert (found["state"], "AAA" in found["missing"][0]) == ("uncertain", True)


def test_a_failing_check_is_uncertain_and_not_an_error(api, past_limits, db, ann, monkeypatch):
    past_limits()
    buy(api)

    def fails(facts, mine):
        raise RuntimeError("made up")

    monkeypatch.setattr("app.rules.evaluate.checks", fails)
    buy(api, symbol="BBB")
    found = get(api, "progress")["days"]
    assert (found["state"], found["missing"]) == ("uncertain", ["the last check failed"])


@pytest.mark.parametrize("ago, state", [(5, "met"), (6, "uncertain")])
def test_days_without_a_sync_are_not_days_without_a_break(
    api, past_limits, db, ann, connection, check_again, ago, state
):
    past_limits()
    started = datetime.now(UTC) - timedelta(days=ago)
    db.add(SyncRun(owner_id=ann.id, connection_id=connection.id, started_at=started, status="ok"))
    db.commit()
    check_again()
    found = get(api, "progress")["days"]
    assert found["state"] == state
    assert found["missing"] == ([] if state == "met" else ["no good sync for 6 days"])


def test_a_connection_that_never_synced_is_not_certain(api, past_limits, db, ann, check_again):
    past_limits()
    check_again()
    assert get(api, "progress")["days"]["state"] == "met"  # kept by hand only
    db.add(
        ConnectionRow(owner_id=ann.id, broker="ibkr", query_id="1", history_start=date(2024, 1, 1))
    )
    db.commit()
    found = get(api, "progress")["days"]
    assert (found["state"], found["missing"]) == ("uncertain", ["the broker has never synced"])


def test_an_account_in_another_currency_is_listed(api, db, past_limits, value):
    past_limits(totalOpenRisk="1")
    db.execute(update(AccountValue).values(currency="EUR"))
    db.commit()
    (account,) = get(api, "room")["accounts"]
    assert account["state"] == "unknown"
