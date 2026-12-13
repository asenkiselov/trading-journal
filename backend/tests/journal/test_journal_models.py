"""TRD-P0-011, 013: what the database itself guarantees."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.journal.models import FillAdjustment, FillRecord, Setup
from app.journal.store import adjustments_by_fill


def record(owner, **other):
    values = dict(
        owner_id=owner.id,
        broker="test",
        account="A1",
        symbol="AAA",
        instrument_type="STK",
        side="buy",
        quantity=Decimal(1),
        price=Decimal(1),
        commission=Decimal(0),
        executed_at=datetime.now(UTC),
        execution_ref="e1",
        source="manual",
    )
    values.update(other)
    return FillRecord(**values)


@pytest.mark.parametrize("other", [{"quantity": Decimal(0)}, {"price": Decimal(-1)}])
def test_quantity_and_price_must_be_positive(db, ann, other):
    db.add(record(ann, **other))
    with pytest.raises(IntegrityError):
        db.commit()


def test_an_execution_is_stored_once(db, ann):
    db.add_all([record(ann), record(ann)])
    with pytest.raises(IntegrityError):
        db.commit()


def test_setup_names_are_unique_ignoring_case(db, ann):
    db.add_all([Setup(owner_id=ann.id, name="Breakout"), Setup(owner_id=ann.id, name="breakout")])
    with pytest.raises(IntegrityError):
        db.commit()


def test_history_is_in_the_order_entered_even_if_the_clock_goes_back(db, ann):
    fill = record(ann)
    db.add(fill)
    db.flush()
    for price, hour in ((2, 12), (3, 11)):  # the second entry carries an earlier time
        db.add(
            FillAdjustment(
                owner_id=ann.id,
                fill_id=fill.id,
                price=Decimal(price),
                reason="x",
                created_at=datetime(2024, 3, 4, hour, tzinfo=UTC),
            )
        )
        db.flush()
    assert [a.price for a in adjustments_by_fill(db, ann.id)[fill.id]] == [2, 3]
