"""RUL-P0-019: the checks on a stored journal. All figures are made up."""

import re
import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import event, select

from app.journal.models import StopEvent, TradeRow
from app.rules.models import LimitSet, TickerBan
from tests.journal.helpers import add as add_fill
from tests.journal.helpers import detail, trades
from tests.rules.conftest import BLANK
from tests.sync.fixtures import borrow, report, statement, trade, value

LIMITS = {
    "riskPerTrade": "0.3",
    "newTradesPerDay": "1",
    "openPositions": "3",
    "positionsPerSector": "1",
    "totalOpenRisk": "0.9",
    "stopDistance": "9",
    "positionSize": "6",
    "lossPerDay": "0.4",
    "lossPerWeek": "0.8",
    "lossPerMonth": "1.2",
}


@pytest.fixture
def past_limits(db, ann):
    """Limits as if they had been saved on that day, long before the test runs."""

    def past_limits(saved_at=datetime(2024, 1, 2, tzinfo=UTC), **over):
        tier = BLANK | LIMITS | over
        row = LimitSet(
            owner_id=ann.id, active="drawdown", drawdown=tier, normal=BLANK, saved_at=saved_at
        )
        db.add(row)
        db.commit()

    return past_limits


@pytest.fixture
def synced(ingest):
    """Friday's value, then a trade in AAA on Monday and one in BBB on Tuesday."""
    ingest(
        report(
            statement(day="20240301", values=[value("10000", day="20240301")]),
            statement(
                day="20240304",
                trades=[trade("e1", "BUY", 10, 50, day="20240304", order="1")],
                values=[value("10000", day="20240304")],
            ),
            statement(
                day="20240305",
                trades=[trade("e2", "BUY", 1, 20, day="20240305", order="2", symbol="BBB")],
            ),
        )
    )


def found(api, symbol="AAA"):
    (row,) = trades(api, symbol=symbol)
    response = api.get("/api/rules/checks", params={"tradeId": row["id"]})
    assert response.status_code == 200, response.text
    return response.json()


def by_rule(api, symbol="AAA"):
    checks = {}
    for check in found(api, symbol)["checks"]:
        checks.setdefault(check["rule"], []).append(check)
    return checks


def set_stop(api, price, at="2024-03-04T15:00:00Z", symbol="AAA", tranche=0):
    (row,) = trades(api, symbol=symbol)
    tranche_id = detail(api, row["id"])["tranches"][tranche]["id"]
    body = {"price": price, "at": at}
    assert api.post(f"/api/tranches/{tranche_id}/stops", json=body).status_code == 201


def test_every_rule_is_judged_and_shows_its_numbers(api, synced, past_limits):
    past_limits()
    set_stop(api, "46")
    checks = by_rule(api)
    assert {rule: [c["status"] for c in found] for rule, found in checks.items()} == {
        "riskPerTrade": ["break"],
        "positionSize": ["ok"],
        "openPositions": ["ok"],
        "positionsPerSector": ["cannot_evaluate"],
        "totalOpenRisk": ["ok"],
        "newTradesPerDay": ["ok"],
        "noStop": ["ok"],
        "stopDistance": ["ok"],
        "bannedTicker": ["ok"],
        "reEntry": ["ok"],
        "noPlan": ["cannot_evaluate"],
        "planFail": ["not_checked"],
        "planTooSoon": ["not_checked"],
        "lossPerDay": ["ok"],
        "lossPerWeek": ["ok"],
        "lossPerMonth": ["cannot_evaluate"],
        "pauseAfterLosses": ["ok"],
    }
    assert checks["riskPerTrade"][0] == {
        "rule": "riskPerTrade",
        "status": "break",
        "at": "2024-03-04T15:00:00+00:00",
        "unit": "percent",
        "limit": "0.3",
        "actual": "0.4",
        "missing": [],
        "tranche": 0,
        "enteredLate": False,
        "retrospective": False,
    }
    assert checks["lossPerMonth"][0]["missing"] == ["the account value before 2024-03-01"]
    assert checks["noStop"][0]["enteredLate"] is True


def test_a_stop_move_is_judged_with_the_open_risk_after_it(api, synced, past_limits):
    past_limits()
    set_stop(api, "48")
    set_stop(api, "40", "2024-03-04T16:00:00Z")
    checks = by_rule(api)
    assert [(c["status"], c["limit"], c["actual"]) for c in checks["stopMoved"]] == [
        ("break", "48", "40")
    ]
    assert [(c["status"], c["actual"]) for c in checks["totalOpenRisk"]] == [
        ("ok", "0.2"),
        ("break", "1"),
    ]


def test_with_no_limits_the_rules_without_a_number_still_apply(api, synced):
    answer = found(api)
    assert (answer["limitsSet"], answer["retrospective"]) == (False, True)
    statuses = {c["rule"]: c["status"] for c in answer["checks"]}
    for field in LIMITS:
        assert statuses[field] == "not_checked"
    assert statuses["bannedTicker"] == statuses["reEntry"] == statuses["pauseAfterLosses"] == "ok"


def test_limits_saved_later_leave_earlier_results_unchanged(api, synced, past_limits, save):
    past_limits()
    set_stop(api, "46")
    before = found(api)
    save(drawdown={"riskPerTrade": "50"})
    assert api.post(
        "/api/rules/bans",
        json={
            "symbol": "AAA", "fromDate": "2999-01-01", "untilDate": "2999-01-02", "reason": "x",
        },
    ).status_code == 201  # fmt: skip
    assert found(api) == before


def test_trades_before_the_first_limits_are_marked_and_use_the_current_ones(api, synced, save):
    set_stop(api, "46")
    save(drawdown={"riskPerTrade": "0.3"})
    answer = found(api)
    assert answer["retrospective"] and all(c["retrospective"] for c in answer["checks"])
    assert by_rule(api)["riskPerTrade"][0]["status"] == "break"
    save(drawdown={"riskPerTrade": "0.4"})
    assert by_rule(api)["riskPerTrade"][0]["status"] == "ok"


def test_the_active_tier_counts(api, synced, db, ann):
    row = LimitSet(
        owner_id=ann.id,
        active="normal",
        drawdown=BLANK | LIMITS,
        normal=BLANK | {"riskPerTrade": "0.6"},
        saved_at=datetime(2024, 1, 2, tzinfo=UTC),
    )
    db.add(row)
    db.commit()
    set_stop(api, "46")
    checks = by_rule(api)
    assert (checks["riskPerTrade"][0]["status"], checks["riskPerTrade"][0]["limit"]) == (
        "ok",
        "0.6",
    )
    assert checks["openPositions"][0]["status"] == "not_checked"


def test_a_ban_and_a_sector_reach_the_checks(api, synced, past_limits, db, ann):
    past_limits(openPositions="1")
    db.add(
        TickerBan(
            owner_id=ann.id,
            symbol="BBB",
            from_date=date(2024, 3, 5),
            until_date=date(2024, 3, 5),
            reason="made up",
            saved_at=datetime(2024, 3, 4, tzinfo=UTC),
        )
    )
    db.commit()
    for symbol in ("AAA", "BBB"):
        api.put("/api/rules/sectors", json={"symbol": symbol, "sector": "Energy"})
    checks = by_rule(api, "BBB")
    assert checks["bannedTicker"][0]["status"] == "break"
    assert checks["positionsPerSector"][0]["status"] == "break"
    assert (checks["openPositions"][0]["status"], checks["openPositions"][0]["actual"]) == (
        "break",
        "2",
    )


def test_voided_and_corrected_fills_count_as_the_journal_counts_them(api, past_limits):
    past_limits(openPositions="1")
    first = add_fill(api, "buy", 10, 50, day=4, symbol="AAA")
    add_fill(api, "buy", 10, 50, day=5, symbol="BBB")
    assert by_rule(api, "BBB")["openPositions"][0]["status"] == "break"
    change = {"executedAt": "2024-03-06T15:00:00Z", "reason": "typed the wrong day"}
    assert api.post(f"/api/fills/{first}/adjustments", json=change).status_code == 201
    assert by_rule(api, "BBB")["openPositions"][0]["status"] == "ok"
    assert by_rule(api, "AAA")["openPositions"][0]["status"] == "break"
    (other,) = trades(api, symbol="BBB")
    assert api.post(f"/api/trades/{other['id']}/void", json={"reason": "x"}).status_code == 200
    assert by_rule(api, "AAA")["openPositions"][0]["status"] == "ok"
    answer = api.get("/api/rules/checks", params={"tradeId": other["id"]}).json()
    assert (answer["judged"], answer["checks"]) == (False, [])


def test_stops_that_disagree_are_not_used(api, synced, past_limits, db):
    past_limits()
    set_stop(api, "46")
    row = db.scalar(select(TradeRow).where(TradeRow.symbol == "AAA"))
    tranche_id = detail(api, str(row.id))["tranches"][0]["id"]
    row.conflict = {"stops": [{"tranche": tranche_id, "prices": ["46", "47"]}]}
    db.commit()
    assert by_rule(api)["riskPerTrade"][0]["status"] == "cannot_evaluate"


def test_stops_to_be_confirmed_are_not_used(api, synced, past_limits, db):
    past_limits()
    set_stop(api, "46")
    db.scalar(select(StopEvent)).confirmed = False
    db.commit()
    checks = by_rule(api)
    assert checks["riskPerTrade"][0]["status"] == "cannot_evaluate"
    assert checks["noStop"][0]["status"] == "cannot_evaluate"


def test_borrow_fees_without_a_trade_count_in_the_loss(api, ingest, past_limits):
    past_limits()
    ingest(
        report(
            statement(day="20240301", values=[value("10000", day="20240301")]),
            statement(day="20240304", borrow=[borrow("ZZZ", "-90")]),
            statement(
                day="20240305",
                trades=[trade("e1", "BUY", 1, 50, day="20240305")],
            ),
        )
    )
    check = by_rule(api)["lossPerWeek"][0]
    assert (check["status"], check["actual"]) == ("break", "0.9")


def test_a_ticker_renamed_by_the_broker_keeps_its_ban(api, ingest, past_limits, db, ann):
    past_limits()
    db.add(
        TickerBan(
            owner_id=ann.id,
            symbol="AAA",
            from_date=date(2024, 3, 4),
            until_date=date(2024, 3, 4),
            reason="made up",
            saved_at=datetime(2024, 3, 1, tzinfo=UTC),
        )
    )
    db.commit()
    api.put("/api/rules/sectors", json={"symbol": "AAA", "sector": "Energy"})
    entered = trade("e1", "BUY", 10, 50)
    ingest(report(statement(trades=[entered])))
    before = {c["rule"]: c["status"] for c in found(api, "AAA")["checks"]}
    renamed = statement(trades=[entered.replace('symbol="AAA"', 'symbol="ZZZ"')])
    ingest(report(renamed, generated="20240401;000000"))
    assert {c["rule"]: c["status"] for c in found(api, "ZZZ")["checks"]} == before
    assert (before["bannedTicker"], before["positionsPerSector"]) == ("break", "ok")


def test_a_borrow_fee_counts_in_a_result_only_once_it_was_charged(api, ingest, past_limits):
    past_limits()
    days = [
        statement(day="20240304", trades=[trade("e1", "SELL", 10, 50, order="1")]),
        statement(
            day="20240305",
            trades=[
                trade("e2", "BUY", 10, 49, day="20240305", order="2"),
                trade("e3", "SELL", 10, 50, day="20240305", time="110000", order="3"),
            ],
            borrow=[borrow("AAA", "-40", day="20240305")],
        ),
    ]
    ingest(report(*days))
    latest = trades(api, symbol="AAA", status="open")[0]["id"]
    ask = lambda: {  # noqa: E731
        c["rule"]: c["status"]
        for c in api.get("/api/rules/checks", params={"tradeId": latest}).json()["checks"]
    }
    # 10 gained less 2 commission; the fee of that day was charged after the entry
    assert ask()["reEntry"] == "ok"
    ingest(report(statement(day="20240304", borrow=[borrow("AAA", "-40")])))
    assert ask()["reEntry"] == "break"


def test_a_break_by_a_hair_does_not_look_like_the_limit(api, ingest, past_limits):
    past_limits(riskPerTrade="0.4")
    ingest(
        report(
            statement(day="20240301", values=[value("100000", day="20240301")]),
            statement(day="20240304", trades=[trade("e1", "BUY", 1, "500.01")]),
        )
    )
    set_stop(api, "100")
    (risk,) = by_rule(api)["riskPerTrade"]
    assert (risk["status"], risk["limit"], risk["actual"]) == ("break", "0.4", "0.40001")


def test_an_order_filled_over_two_days_is_judged_at_its_worst(api, ingest, past_limits):
    past_limits()
    parts = [
        statement(
            day=day,
            trades=[trade(ref, "BUY", 10, 50, day=day, order="1")],
            values=[value(total, day=day)],
        )
        for day, ref, total in (("20240304", "e1", "5000"), ("20240305", "e2", "90000"))
    ]
    ingest(report(statement(day="20240301", values=[value("5000", day="20240301")]), *parts))
    (size,) = by_rule(api)["positionSize"]
    # 500 of 5,000 on the first day, 1,000 of 5,000 on the second
    assert (size["status"], size["actual"], size["at"][:10]) == ("break", "20", "2024-03-05")


def test_only_the_owner_can_ask(api, synced, other_api, client):
    (row,) = trades(api, symbol="AAA")
    asked = {"params": {"tradeId": row["id"]}}
    assert other_api.get("/api/rules/checks", **asked).status_code == 404
    assert client.get("/api/rules/checks", **asked).status_code == 401
    unknown = {"params": {"tradeId": str(uuid.uuid4())}}
    assert api.get("/api/rules/checks", **unknown).status_code == 404
    assert api.get("/api/rules/checks").status_code == 422


def test_one_request_reads_each_table_once(api, synced, past_limits):
    past_limits()
    (row,) = trades(api, symbol="AAA")
    read = []

    def listen(connection, cursor, statement, *_):
        read.extend(re.findall(r"\bFROM (\w+)", statement))

    engine = api.app.state.engine
    event.listen(engine, "before_cursor_execute", listen)
    assert api.get("/api/rules/checks", params={"tradeId": row["id"]}).status_code == 200
    event.remove(engine, "before_cursor_execute", listen)
    read = [table for table in read if table not in ("users", "sessions")]
    assert len(read) == len(set(read)), sorted(read)
    assert {"fills", "trades", "limit_sets", "ticker_bans", "account_values"} <= set(read)


def test_a_good_sync_after_the_day_turns_a_missing_stop_into_a_break(api, synced, db, connection):
    from app.sync.models import SyncRun

    assert by_rule(api)["noStop"][0]["status"] == "cannot_evaluate"

    def run(status, at):
        db.add(
            SyncRun(
                owner_id=connection.owner_id,
                connection_id=connection.id,
                started_at=at,
                status=status,
            )
        )
        db.commit()

    run("ok", datetime(2024, 3, 4, 21, tzinfo=UTC))
    run("failed", datetime(2024, 3, 6, tzinfo=UTC))
    assert by_rule(api)["noStop"][0]["status"] == "cannot_evaluate"
    run("ok", datetime(2024, 3, 5, 5, tzinfo=UTC))
    assert by_rule(api)["noStop"][0]["status"] == "break"
