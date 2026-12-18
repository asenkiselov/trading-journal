"""Phase 10c Task 1: daily price bars, one per owner, symbol and day (API-P1-001; D10c-1)."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Numeric, inspect
from sqlalchemy.exc import IntegrityError

from app.bars.models import PriceBar
from app.users import create_user
from tests.journal.conftest import PASSWORD


def bar(owner_id, day=date(2026, 6, 1), close="101.25"):
    return PriceBar(
        owner_id=owner_id,
        symbol="MADE",
        day=day,
        open=Decimal("100"),
        high=Decimal("102"),
        low=Decimal("99.5"),
        close=Decimal(close),
        volume=1000,
        author="user",
    )


def test_prices_are_exact_numbers():
    for name in ("open", "high", "low", "close"):
        assert isinstance(PriceBar.__table__.c[name].type, Numeric)


def test_the_table_exists_with_its_key(engine):
    names = {c["name"] for c in inspect(engine).get_columns("price_bars")}
    assert {"owner_id", "symbol", "day", "open", "high", "low", "close", "volume"} <= names


def test_one_bar_per_owner_symbol_and_day(db, ann):
    db.add_all([bar(ann.id), bar(ann.id, close="101.30")])
    with pytest.raises(IntegrityError):
        db.commit()


def test_two_owners_may_hold_the_same_day(db, ann):
    bob = create_user(db, "bob", PASSWORD)
    db.add_all([bar(ann.id), bar(bob.id)])
    db.commit()
    stored = db.query(PriceBar).filter_by(owner_id=ann.id).one()
    assert stored.close == Decimal("101.25")
