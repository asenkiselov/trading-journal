"""RUL-P0-017, spec 4 property 5: no reason is lost when corrected fills regroup the trades."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import delete, select, update

from app.journal.models import FillRecord, StopEvent, TradeRow, TrancheRow
from app.journal.rebuild import rebuild
from app.journal.store import lock
from app.models import now
from app.rules import breaks
from app.rules.models import BreakCheck, BreakRow, LimitSet
from app.sync.models import AccountValue
from tests.journal.helpers import add as add_fill
from tests.journal.helpers import detail, trades
from tests.rules.conftest import BLANK
from tests.sync.fixtures import ACCOUNT, report, statement, trade, value

NOTHING = {"openPositions": "0", "positionSize": "0"}  # every entry breaks both


def bought(ref, day, order, quantity=10, time="100000", **more):
    return trade(ref, "BUY", quantity, 50, day=day, time=time, order=order, **more)


def sold(ref, day, quantity=10, time="120000"):
    return trade(ref, "SELL", quantity, 51, day=day, time=time, order=f"s-{ref}")


def day(name, *fills, generated=None):
    return report(statement(day=name, trades=list(fills)), generated=generated)


def by_reason(stored):
    return {r.reason: r for r in stored() if r.reason}


def values(ingest, days):
    for name in days:  # one report each, or the days between would count as reported empty
        ingest(report(statement(day=name, values=[value("10000", day=name)])))


def two_trades(ingest, past_limits):
    past_limits(**NOTHING)
    values(ingest, ["20240301", "20240306"])
    ingest(day("20240304", bought("e1", "20240304", "1")))
    ingest(day("20240305", sold("e2", "20240305")))
    ingest(day("20240307", bought("e3", "20240307", "3")))


def merge(ingest):
    """A buy that arrives late: the position never went flat, so there is one trade."""
    late = bought("e4", "20240305", "4", quantity=5, time="110000")
    ingest(day("20240305", late, sold("e2", "20240305"), generated="20240401;000000"))


def test_merged_trades_bring_their_breaks_with_them(
    ingest, past_limits, check_again, stored, explain, api, db
):
    two_trades(ingest, past_limits)
    check_again()
    second, first = [t["id"] for t in trades(api)]
    for row in stored():
        explain(row, f"{row.rule} of {'first' if str(row.trade_id) == first else 'second'}")
    merge(ingest)
    check_again()
    (merged,) = trades(api)
    reasons = by_reason(stored)
    # an entry's break follows the entry
    size = reasons["positionSize of second"]
    assert str(size.trade_id) == merged["id"] and size.cleared_at is None
    entries = [t["id"] for t in detail(api, merged["id"])["tranches"]]
    assert size.cause in {f"entry:{i}" for i in entries}
    # the trade's own break is there once, with the older reason; the other is history
    assert reasons["openPositions of first"].cleared_at is None
    assert reasons["openPositions of second"].cleared_at
    assert str(reasons["openPositions of second"].trade_id) == merged["id"]


def test_the_only_reason_stays_open_when_two_breaks_meet(
    ingest, past_limits, check_again, stored, explain, api
):
    two_trades(ingest, past_limits)
    check_again()
    second = trades(api)[0]["id"]
    explain(next(r for r in stored("openPositions") if str(r.trade_id) == second), "only one")
    merge(ingest)
    check_again()
    assert [
        (r.reason, bool(r.cleared_at)) for r in stored("openPositions") if not r.cleared_at
    ] == [("only one", False)]


def test_entries_that_become_one_keep_one_open_break(
    ingest, past_limits, check_again, stored, explain, api
):
    past_limits(**NOTHING)
    values(ingest, ["20240301", "20240306"])
    # the same order number, with the trade closed in between
    ingest(day("20240304", bought("e1", "20240304", "1")))
    ingest(day("20240305", sold("e2", "20240305")))
    ingest(day("20240307", bought("e3", "20240307", "1")))
    check_again()
    for number, row in enumerate(stored("positionSize")):
        explain(row, f"size {number}")
    late = bought("e4", "20240305", "1", quantity=5, time="110000")
    ingest(day("20240305", late, sold("e2", "20240305"), generated="20240401;000000"))
    check_again()
    (merged,) = trades(api)
    assert len(detail(api, merged["id"])["tranches"]) == 1
    found = stored("positionSize")
    assert [(r.reason, bool(r.cleared_at)) for r in found] == [("size 0", False), ("size 1", True)]


@pytest.mark.parametrize("swapped", [False, True])
def test_entries_of_two_trades_that_become_one_in_the_later_trade(
    api, past_limits, db, stored, explain, check_again, swapped
):
    """The entry kept can be either row, so both orders of their ids are tried."""
    past_limits(openPositions="0", newTradesPerDay="0", stopDistance="1")
    add_fill(api, "buy", 5, 50, day=4, orderRef="1")
    add_fill(api, "buy", 5, 50, day=6, orderRef="X")
    sale = add_fill(api, "sell", 10, 51, day=8)
    add_fill(api, "buy", 5, 50, day=11, orderRef="X")
    low, high = (uuid.UUID(int=n) for n in ((2, 1) if swapped else (1, 2)))
    rows = db.scalars(select(TrancheRow).order_by(TrancheRow.position.desc())).all()
    second = next(t for t in rows if t.position == 1)
    third = next(t for t in rows if t.position == 0 and t.trade_id != second.trade_id)
    db.execute(update(TrancheRow).where(TrancheRow.id == second.id).values(id=low))
    db.execute(update(TrancheRow).where(TrancheRow.id == third.id).values(id=high))
    db.commit()
    for entry in (low, high):
        stop = {"price": "45", "at": "2024-03-11T15:00:00Z"}
        assert api.post(f"/api/tranches/{entry}/stops", json=stop).status_code == 201
    for number, row in enumerate(r for r in stored("stopDistance") if not r.cleared_at):
        explain(row, f"reason {number}")
    assert len(by_reason(stored)) == 2
    change = {"quantity": "5", "executedAt": "2024-03-05T15:00:00Z", "reason": "typed wrong"}
    response = api.post(f"/api/fills/{sale}/adjustments", json=change)
    assert response.status_code == 201, response.text
    kept = by_reason(stored)
    assert {reason: bool(r.cleared_at) for reason, r in kept.items()} == {
        "reason 0": False,
        "reason 1": True,
    }
    newest = trades(api)[0]
    assert str(kept["reason 0"].trade_id) == newest["id"]


def test_duplicates_from_before_the_first_limits_leave_no_history(
    ingest, save, check_again, stored
):
    ingest(day("20240304", bought("e1", "20240304", "1")))
    ingest(day("20240305", sold("e2", "20240305")))
    ingest(day("20240307", bought("e3", "20240307", "3")))
    save(drawdown={"openPositions": "0"})
    assert len(stored("openPositions")) == 2
    merge(ingest)
    check_again()
    assert [r.cleared_at for r in stored("openPositions")] == [None]


def test_the_synced_copy_of_a_typed_fill_takes_over_its_breaks(
    ingest, past_limits, check_again, stored, explain, api
):
    past_limits(positionSize="0")
    values(ingest, ["20240301"])
    typed = {"broker": "ibkr", "account": ACCOUNT, "confirmDuplicate": True}
    manual = add_fill(api, "buy", 10, 50, day=4, **typed)
    (row,) = [r for r in stored("positionSize") if not r.cleared_at]
    explain(row, "why")
    ingest(day("20240304", bought("e1", "20240304", "1")))
    assert api.post(f"/api/fills/{manual}/void", json={"reason": "synced"}).status_code == 200
    (row,) = [r for r in stored("positionSize") if not r.cleared_at]
    assert row.reason == "why"


def test_a_cancelled_and_restored_trade_has_its_break_again(
    ingest, past_limits, check_again, stored, explain, api
):
    past_limits(**NOTHING)
    values(ingest, ["20240301", "20240306"])
    ingest(day("20240304", bought("e1", "20240304", "1")))
    check_again()
    ids = {r.rule: r.id for r in stored()}
    for row in stored():
        explain(row, row.rule)
    ingest(day("20240304", generated="20240401;000000"))
    check_again()
    assert trades(api) == [] and all(r.cleared_at for r in stored())
    ingest(day("20240304", bought("e1", "20240304", "1"), generated="20240402;000000"))
    check_again()
    assert {r.rule: (r.id, r.reason, r.cleared_at) for r in stored()} == {
        rule: (i, rule, None) for rule, i in ids.items()
    }


def test_a_cancelled_and_restored_add_has_its_break_again(
    ingest, past_limits, check_again, stored, explain, api
):
    past_limits(**NOTHING)
    values(ingest, ["20240301", "20240306"])
    first = bought("e1", "20240304", "1")
    ingest(day("20240304", first, bought("e2", "20240304", "2", time="110000")))
    check_again()
    added = next(r for r in stored("positionSize") if r.tranche == 1)
    kept = added.id
    explain(added, "the add")
    ingest(day("20240304", first, generated="20240401;000000"))
    check_again()
    assert by_reason(stored)["the add"].cleared_at
    (row,) = trades(api)
    assert row["needsReview"] and detail(api, row["id"])["conflict"] is None
    again = bought("e2", "20240304", "2", time="110000")
    ingest(day("20240304", first, again, generated="20240402;000000"))
    check_again()
    back = by_reason(stored)["the add"]
    assert (back.id, back.cleared_at, back.tranche) == (kept, None, 1)
    assert len(stored("positionSize")) == 2


def test_a_split_takes_the_break_of_an_add_to_its_new_trade(
    ingest, past_limits, check_again, stored, explain, api
):
    past_limits(**NOTHING)
    values(ingest, ["20240301", "20240306"])
    ingest(day("20240304", bought("e1", "20240304", "1")))
    ingest(day("20240306", bought("e2", "20240306", "2")))
    check_again()
    explain(next(r for r in stored("positionSize") if r.tranche == 1), "the add")
    ingest(day("20240305", sold("e3", "20240305")))
    check_again()
    newest = trades(api)[0]
    moved = by_reason(stored)["the add"]
    assert (str(moved.trade_id), moved.tranche, moved.cleared_at) == (newest["id"], 0, None)
    assert len(stored("positionSize")) == 2


def test_a_new_ticker_keeps_the_breaks(ingest, past_limits, check_again, stored, explain):
    past_limits(**NOTHING)
    values(ingest, ["20240301", "20240306"])
    ingest(day("20240304", bought("e1", "20240304", "1")))
    check_again()
    for row in stored():
        explain(row, row.rule)
    before = {r.id: r.reason for r in stored()}
    ingest(
        day("20240304", bought("e1", "20240304", "1", symbol="ZZZ"), generated="20240401;000000")
    )
    check_again()
    assert {r.id: r.reason for r in stored()} == before
    assert {(r.symbol, r.cleared_at) for r in stored()} == {("ZZZ", None)}


steps = st.lists(
    st.one_of(
        st.tuples(
            st.just("add"),
            st.sampled_from(["buy", "sell"]),
            st.integers(1, 3),
            st.integers(0, 12),
            st.sampled_from(["o1", "o2", "o3", None]),
        ),
        st.tuples(st.just("cancel"), st.integers(0, 9)),
        st.tuples(st.just("restore"), st.integers(0, 9)),
        st.tuples(st.just("stop"), st.integers(0, 9), st.sampled_from([8, 9, 11])),
        st.tuples(st.just("move"), st.integers(0, 9), st.integers(0, 12)),
    ),
    min_size=2,
    max_size=9,
)


@settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(steps=steps)
def test_no_reason_is_lost_and_no_open_break_is_doubled(db, ann, steps):
    owner, key = ann.id, ("test", "A1", "AAA")
    db.rollback()
    for model in (BreakRow, StopEvent, TrancheRow, TradeRow, FillRecord):
        db.execute(delete(model).where(model.owner_id == owner))
    db.commit()
    if not db.scalar(select(LimitSet)):
        tight = BLANK | dict.fromkeys(("openPositions", "positionSize", "stopDistance"), "0")
        saved_at = datetime(2024, 1, 2, tzinfo=UTC)
        db.add(
            LimitSet(
                owner_id=owner, active="normal", drawdown=BLANK, normal=tight, saved_at=saved_at
            )
        )
        for number in range(20):
            db.add(
                AccountValue(
                    owner_id=owner, broker="test", account="A1", currency="USD", total=Decimal(99),
                    cash=Decimal(99), stock=Decimal(0),
                    day=date(2024, 3, 8) + timedelta(days=number), reported_at=saved_at,
                )
            )  # fmt: skip
        db.commit()
    visible = select(FillRecord).where(FillRecord.cancelled_at.is_(None))
    start, fills, written = datetime(2024, 3, 10, tzinfo=UTC), [], set()
    for number, (what, *how) in enumerate(steps):
        if what == "add":
            side, quantity, at, order = how
            record = FillRecord(
                owner_id=owner, broker="test", account="A1", symbol="AAA", instrument_type="STK",
                side=side, quantity=Decimal(quantity), price=Decimal(10), commission=Decimal(0),
                executed_at=start + timedelta(days=at), execution_ref=f"e{number}",
                order_ref=order, source="synced",
            )  # fmt: skip
            db.add(record)
            fills.append(record)
        elif fills:
            record = fills[how[0] % len(fills)]
            if what == "stop":
                holding = [
                    t for t in db.scalars(select(TrancheRow)) if str(record.id) in t.fill_ids
                ]
                for tranche in holding:
                    for kind, price in (("original", how[1]), ("move", how[1] - 1)):
                        db.add(
                            StopEvent(
                                owner_id=owner, tranche_id=tranche.id, kind=kind, author="ann",
                                price=Decimal(price), effective_at=record.executed_at,
                            )
                        )  # fmt: skip
            elif what == "move":
                record.executed_at = start + timedelta(days=how[1])
            else:
                record.cancelled_at = now() if what == "cancel" else None
        db.flush()
        rebuild(db, owner, *key)
        lock(db, owner)
        breaks.refresh(db, owner)
        db.commit()
        assert db.get(BreakCheck, owner).failed_at is None
        rows = db.scalars(select(BreakRow).where(BreakRow.owner_id == owner)).all()
        # with no position allowed, every open trade has a break
        assert bool([r for r in rows if not r.cleared_at]) == bool(db.scalars(visible).all())
        assert {r.reason for r in rows if r.reason} == written
        current = [(r.trade_id, r.rule, r.cause) for r in rows if not r.cleared_at]
        assert len(current) == len(set(current))
        for row in rows:
            if not row.reason and not row.cleared_at:
                row.reason = f"{row.rule} {row.id}"
                row.explained_at = now()
                written.add(row.reason)
        db.commit()
