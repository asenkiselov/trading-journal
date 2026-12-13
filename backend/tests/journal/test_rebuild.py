"""TRD-P0-001, 006, SYNC-P0-006: rebuilding trades keeps what the user added."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.journal import rebuild as rebuild_module
from app.journal.models import FillRecord, Setup, StopEvent, TradeRow, TrancheRow
from app.journal.rebuild import rebuild
from app.journal.store import lock

KEY = ("test", "A1", "AAA")


@pytest.fixture
def store_fill(db, ann):
    def store_fill(side, quantity, day, order=None):
        number = len(db.scalars(select(FillRecord)).all()) + 1
        record = FillRecord(
            owner_id=ann.id,
            broker="test",
            account="A1",
            symbol="AAA",
            instrument_type="STK",
            side=side,
            quantity=Decimal(quantity),
            price=Decimal(10),
            commission=Decimal(0),
            executed_at=datetime(2024, 3, 10, tzinfo=UTC) + timedelta(days=day),
            execution_ref=f"e{number}",
            order_ref=order,
            source="synced",
        )
        db.add(record)
        db.flush()
        return str(record.id)

    return store_fill


@pytest.fixture
def add(db, ann, store_fill):
    def add(*args):
        fill_id = store_fill(*args)
        rebuild(db, ann.id, *KEY)
        db.commit()
        return fill_id

    return add


def rows(db, model):
    db.expire_all()
    return db.scalars(select(model)).all()


def ids(db):
    return sorted(t.id for t in rows(db, TradeRow)), sorted(t.id for t in rows(db, TrancheRow))


def tranche_of(db, fill_id):
    (found,) = [t for t in rows(db, TrancheRow) if fill_id in t.fill_ids]
    return found


def trade_of(db, fill_id):
    return db.get(TradeRow, tranche_of(db, fill_id).trade_id)


def put_stop(db, ann, fill_id, price):
    db.add(
        StopEvent(
            owner_id=ann.id,
            tranche_id=tranche_of(db, fill_id).id,
            kind="original",
            price=Decimal(price),
            effective_at=datetime.now(UTC),
            author="ann",
        )
    )
    db.commit()


def stops_of(db, fill_id):
    tranche = tranche_of(db, fill_id)
    return sorted(int(s.price) for s in rows(db, StopEvent) if s.tranche_id == tranche.id)


def note(db, fill_id, words):
    trade_of(db, fill_id).notes = words
    db.commit()


def test_running_twice_changes_nothing(db, ann, add):
    add("buy", 2, 0, "o1")
    add("sell", 3, 1)
    before = ids(db)
    rebuild(db, ann.id, *KEY)
    db.commit()
    assert ids(db) == before and len(before[0]) == 2


def test_setup_and_stop_survive_an_earlier_fill_that_arrives_late(db, ann, add):
    second = add("buy", 2, 5, "o2")
    setup = Setup(owner_id=ann.id, name="Breakout")
    db.add(setup)
    db.flush()
    trade = trade_of(db, second)
    trade.setup_id, trade.notes = setup.id, "mine"
    db.commit()
    put_stop(db, ann, second, 8)
    trade_id, tranche_id = trade.id, tranche_of(db, second).id
    add("buy", 1, 0, "o1")
    after = trade_of(db, second)
    assert (after.id, after.setup_id, after.notes) == (trade_id, setup.id, "mine")
    assert tranche_of(db, second).id == tranche_id and stops_of(db, second) == [8]
    assert after.conflict is None


def test_a_stop_follows_its_entry_into_another_trade(db, ann, add):
    add("buy", 1, 0, "o1")
    later = add("buy", 1, 3, "o2")
    put_stop(db, ann, later, 9)
    add("sell", 1, 1)  # flat before o2, so o2 is now its own trade
    assert len(rows(db, TradeRow)) == 2
    assert stops_of(db, later) == [9]
    assert trade_of(db, later).opening_fill_id.hex == later.replace("-", "")


def test_an_order_number_used_again_does_not_move_a_stop(db, ann, add):
    kept = add("buy", 1, 5, "o1")
    add("sell", 1, 6)
    put_stop(db, ann, kept, 9)
    note(db, kept, "mine")
    trade_id = trade_of(db, kept).id
    earlier = add("buy", 1, 1, "o1")
    add("sell", 1, 2)
    assert stops_of(db, kept) == [9] and stops_of(db, earlier) == []
    assert (trade_of(db, kept).id, trade_of(db, kept).notes) == (trade_id, "mine")


def test_a_late_opposite_fill_leaves_the_entries_in_their_direction(db, ann, add):
    bought = add("buy", 10, 5, "o1")
    note(db, bought, "long idea")
    put_stop(db, ann, bought, 9)
    trade_id = trade_of(db, bought).id
    add("sell", 4, 0)  # closes nothing earlier: it opens a short that the buy then covers
    long = trade_of(db, bought)
    assert (long.id, long.direction, long.notes) == (trade_id, "long", "long idea")
    assert stops_of(db, bought) == [9]
    assert [t.notes for t in rows(db, TradeRow) if t.direction == "short"] == [""]


def test_an_entry_that_turns_into_an_exit_keeps_its_stop_and_notes(db, ann, add):
    bought = add("buy", 3, 5, "o1")
    note(db, bought, "long idea")
    put_stop(db, ann, bought, 9)
    add("sell", 10, 0)
    (short,) = rows(db, TradeRow)
    assert short.direction == "short" and short.notes == ""
    assert "long idea" in short.conflict["notes"] and short.conflict["stops"]
    assert [int(s.price) for s in rows(db, StopEvent)] == [9]


def test_merging_three_trades_keeps_every_note(db, ann, add):
    bought = []
    for day, words in ((0, "one"), (3, "two"), (6, "three")):
        bought.append(add("buy", 1, day))
        note(db, bought[-1], words)
        if day < 6:
            add("sell", 1, day + 1)
    first = trade_of(db, bought[0]).id
    add("buy", 1, 0.5)  # the position never went flat
    (merged,) = rows(db, TradeRow)
    assert merged.id == first and merged.notes == "one"
    assert merged.conflict == {"notes": ["one", "two", "three"]}


def test_two_stops_meeting_on_one_entry_are_flagged(db, ann, add):
    first = add("buy", 1, 0, "o1")
    add("sell", 1, 1)
    second = add("buy", 1, 3, "o1")
    put_stop(db, ann, first, 8)
    put_stop(db, ann, second, 9)
    add("buy", 1, 0.5)
    (merged,) = rows(db, TradeRow)
    assert stops_of(db, first) == [8, 9] and merged.conflict["stops"]


def test_a_failure_leaves_the_old_trades(db, ann, add, store_fill, monkeypatch):
    add("buy", 1, 5, "o1")
    (trade,) = rows(db, TradeRow)
    opened_with = trade.opening_fill_id
    store_fill("buy", 1, 0, "o0")  # would change the opening fill
    db.commit()

    def broken(*_):
        raise RuntimeError("boom")

    monkeypatch.setattr(rebuild_module, "_place_tranches", broken)
    with pytest.raises(RuntimeError):
        rebuild(db, ann.id, *KEY)
    db.rollback()
    assert rows(db, TradeRow)[0].opening_fill_id == opened_with


def test_changes_and_reads_take_turns(db, engine, ann):
    owner = ann.id
    rebuild(db, owner, *KEY)  # holds the lock until the transaction ends
    for shared in (False, True):
        with Session(engine) as second:
            second.execute(text("set lock_timeout = '300ms'"))
            with pytest.raises(OperationalError):
                lock(second, owner, shared=shared)
    db.rollback()


def test_a_corrected_stop_is_not_a_disagreement(db, ann, add):
    first = add("buy", 1, 0, "o1")
    add("sell", 1, 1)
    add("buy", 1, 3, "o1")
    put_stop(db, ann, first, 8)
    db.add(
        StopEvent(
            owner_id=ann.id,
            tranche_id=tranche_of(db, first).id,
            kind="correction",
            price=Decimal(7),
            effective_at=datetime.now(UTC),
            author="ann",
        )
    )
    db.commit()
    add("buy", 1, 0.5)
    (merged,) = rows(db, TradeRow)
    assert stops_of(db, first) == [7, 8] and merged.conflict is None
