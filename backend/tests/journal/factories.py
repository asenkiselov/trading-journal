"""Made-up fills, stops and fees for the journal tests."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from app.journal.grouping import Fill
from app.journal.results import BorrowFee, Stop

START = datetime(2024, 3, 4, 15, 0, tzinfo=UTC)


def D(value):
    return Decimal(str(value))


def fill(side, quantity, price, at=0, *, commission="0", order=None, symbol="AAA", **other):
    """`at` is in days after START; fills at the same `at` are ordered by their reference."""
    number = other.pop("number", None) or uuid.uuid4().int % 10**9
    values = dict(
        id=uuid.UUID(int=number),
        broker="test",
        account="A1",
        symbol=symbol,
        instrument_type="STK",
        side=side,
        quantity=D(quantity),
        price=D(price),
        commission=D(commission),
        executed_at=START + timedelta(days=at),
        execution_ref=f"x{number:012d}",
        order_ref=order,
    )
    values.update(other)
    return Fill(**values)


def stop(price, kind="original", at=0, confirmed=True, estimated=False):
    return Stop(
        kind=kind,
        price=D(price),
        effective_at=START + timedelta(days=at),
        confirmed=confirmed,
        estimated=estimated,
    )


def fee(amount, day=0, symbol="AAA"):
    return BorrowFee(
        broker="test",
        account="A1",
        symbol=symbol,
        fee_date=date(2024, 3, 4) + timedelta(days=day),
        amount=D(amount),
    )
