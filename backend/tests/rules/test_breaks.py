"""RUL-P0-017 to 019, RUL-P1-002: breaks are stored once, and cleared only by the data."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.journal.models import TradeRow
from app.rules import breaks, evaluate
from app.rules.models import BreakCheck, BreakRow, TickerBan
from tests.journal.helpers import add, trades
from tests.rules.conftest import BLANK

# two positions on two days; with one allowed, the second breaks
ONE_OPEN = {"openPositions": "1"}


@pytest.fixture
def two_open(api):
    return add(api, "buy", 10, 50, day=4, symbol="AAA"), add(
        api, "buy", 10, 50, day=5, symbol="BBB"
    )


def as_values(row):
    return {c.name: getattr(row, c.name) for c in BreakRow.__table__.columns}


def correct(api, fill_id, **change):
    response = api.post(f"/api/fills/{fill_id}/adjustments", json=change | {"reason": "x"})
    assert response.status_code == 201, response.text


def test_a_break_keeps_its_rule_limit_actual_value_and_time(
    two_open, past_limits, check_again, stored, api
):
    past_limits(**ONE_OPEN)
    check_again()
    (found,) = stored("openPositions")
    assert (found.limit_value, found.actual_value) == (1, 2)
    assert found.happened_at == datetime(2024, 3, 5, 15, tzinfo=UTC)
    assert (found.symbol, found.cause) == ("BBB", "trade")
    assert str(found.trade_id) == trades(api, symbol="BBB")[0]["id"]
    assert (found.reason, found.cleared_at, found.retrospective) == (None, None, False)


def test_checking_again_changes_nothing(two_open, past_limits, check_again, stored, explain):
    past_limits(**ONE_OPEN, positionSize="1")
    check_again()
    explain(stored("openPositions")[0])
    before = [as_values(r) for r in stored()]
    assert before
    check_again()
    assert [as_values(r) for r in stored()] == before


def test_a_corrected_cause_clears_the_break_and_keeps_its_reason(
    two_open, past_limits, check_again, stored, explain, api
):
    past_limits(**ONE_OPEN)
    check_again()
    (found,) = stored("openPositions")
    kept = found.id
    explain(found, "kept")
    # the first trade really came later, so now it is the second position
    correct(api, two_open[0], executedAt="2024-03-06T15:00:00Z")
    check_again()
    old, new = sorted(stored("openPositions"), key=lambda r: r.symbol, reverse=True)
    assert (old.id, old.reason) == (kept, "kept") and old.cleared_at
    assert (new.symbol, new.reason, new.cleared_at) == ("AAA", None, None)
    # and back again: the same record, with its reason
    correct(api, two_open[0], executedAt="2024-03-04T15:00:00Z")
    check_again()
    old, new = sorted(stored("openPositions"), key=lambda r: r.symbol, reverse=True)
    assert (old.id, old.reason, old.cleared_at) == (kept, "kept", None)
    assert new.cleared_at


def test_figures_follow_a_correction_and_the_explained_one_is_kept(
    two_open, past_limits, check_again, stored, explain, api
):
    past_limits(**ONE_OPEN)
    check_again()
    explain(stored("openPositions")[0])
    add(api, "buy", 1, 50, day=3, symbol="CCC")
    check_again()
    found = next(r for r in stored("openPositions") if r.symbol == "BBB")
    assert (found.actual_value, found.explained_actual, found.reason) == (3, 2, "made-up reason")


def test_not_knowing_does_not_clear_a_break(db, ann, api, past_limits, check_again, stored):
    past_limits()
    add(api, "buy", 10, 50)
    trade = db.scalar(select(TradeRow))
    trade.no_plan = True
    db.commit()
    check_again()
    assert [r.cleared_at for r in stored("noPlan")] == [None]
    trade = db.scalar(select(TradeRow))
    trade.no_plan = False  # and no setup either, so it cannot be judged
    db.commit()
    check_again()
    assert [r.cleared_at for r in stored("noPlan")] == [None]
    trade = db.scalar(select(TradeRow))
    trade.setup_id = uuid.UUID(api.post("/api/setups", json={"name": "x"}).json()["id"])
    trade.setup_confirmed = True
    db.commit()
    check_again()
    assert stored("noPlan")[0].cleared_at


def test_voiding_the_trade_clears_its_breaks(two_open, past_limits, check_again, stored, api):
    past_limits(**ONE_OPEN)
    check_again()
    (row,) = trades(api, symbol="BBB")
    assert api.post(f"/api/trades/{row['id']}/void", json={"reason": "x"}).status_code == 200
    check_again()
    assert [bool(r.cleared_at) for r in stored("openPositions")] == [True]


def test_new_limits_and_bans_leave_earlier_breaks_alone(
    two_open, past_limits, check_again, stored, save, db, ann
):
    past_limits(**ONE_OPEN)
    check_again()
    before = [as_values(r) for r in stored()]
    assert before
    save(drawdown={"openPositions": "9", "positionSize": "0"})
    db.add(
        TickerBan(
            owner_id=ann.id, symbol="AAA", from_date=date(2024, 3, 1), until_date=date(2024, 3, 9),
            reason="x", saved_at=datetime(2024, 3, 20, tzinfo=UTC),
        )
    )  # fmt: skip
    db.commit()
    check_again()
    assert [as_values(r) for r in stored()] == before


def test_breaks_from_before_the_first_limits_follow_the_current_ones(
    two_open, save, check_again, stored
):
    check_again()
    assert stored("openPositions") == []
    save(drawdown=ONE_OPEN)
    check_again()
    assert [r.retrospective for r in stored("openPositions")] == [True]
    save(drawdown={"openPositions": "2"})
    check_again()
    assert stored("openPositions") == []  # nobody broke a rule here, so there is no history


def test_a_retrospective_break_with_a_reason_is_kept(two_open, save, check_again, stored, explain):
    save(drawdown=ONE_OPEN)
    check_again()
    explain(stored("openPositions")[0])
    save(drawdown=BLANK)
    check_again()
    assert [bool(r.cleared_at) for r in stored("openPositions")] == [True]


def test_trades_that_cannot_be_judged_are_listed(two_open, past_limits, check_again, db, ann, api):
    past_limits(positionSize="5")
    check_again()
    check = db.get(BreakCheck, ann.id)
    assert check.checked_at and not check.failed_at
    mine = {t["id"]: t["symbol"] for t in trades(api)}
    assert {u["tradeId"]: u["symbol"] for u in check.unknown} == mine
    assert all("positionSize" in u["rules"] for u in check.unknown)


def test_a_failure_keeps_the_change_and_the_old_breaks(
    two_open, past_limits, check_again, stored, db, ann, monkeypatch
):
    past_limits(**ONE_OPEN)
    check_again()
    before = [as_values(r) for r in stored()]
    worked = evaluate.check_all

    def broken(facts):
        raise ValueError("AAA 12345.67")

    monkeypatch.setattr(evaluate, "check_all", broken)
    trade = db.scalar(select(TradeRow).where(TradeRow.symbol == "AAA"))
    trade.notes = "typed at the same time"
    breaks.refresh(db, ann.id)
    db.commit()
    db.expire_all()
    check = db.get(BreakCheck, ann.id)
    assert check.failed_at and check.checked_at and check.error == "ValueError"
    assert db.scalar(select(TradeRow.notes).where(TradeRow.symbol == "AAA"))
    assert [as_values(r) for r in stored()] == before
    monkeypatch.setattr(evaluate, "check_all", worked)
    check_again()
    check = db.get(BreakCheck, ann.id)
    assert (check.failed_at, check.error) == (None, None)


def test_figures_are_those_of_the_single_check(
    two_open, past_limits, check_again, stored, api, ingest
):
    past_limits(newTradesPerDay="0", openPositions="1")
    check_again()
    assert {r.rule for r in stored()} == {"newTradesPerDay", "openPositions"}
    for row in stored():
        params = {"tradeId": str(row.trade_id)}
        shown = api.get("/api/rules/checks", params=params).json()["checks"]
        (same,) = [c for c in shown if (c["rule"], c["status"]) == (row.rule, "break")]
        assert (Decimal(same["limit"]), Decimal(same["actual"])) == (
            row.limit_value,
            row.actual_value,
        )


def test_another_owner_is_not_touched(two_open, past_limits, check_again, stored, db, other_api):
    other = add(other_api, "buy", 10, 50)
    past_limits(**ONE_OPEN)
    check_again()
    assert other and {r.symbol for r in stored()} <= {"AAA", "BBB"}
    assert len({r.owner_id for r in stored()}) == 1
