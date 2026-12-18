"""What the API accepts. Money, prices and quantities are sent as text, never as numbers."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    WithJsonSchema,
    model_validator,
)
from pydantic.alias_generators import to_camel

LIMIT = Decimal("1000000000")


def _text_only(value):
    if not isinstance(value, str):
        raise ValueError("send numbers as text")
    return value


def no_nul(value):
    if "\x00" in value:
        raise ValueError("unusable character")
    return value


def _sensible_time(value):
    if not datetime(1990, 1, 1, tzinfo=UTC) <= value <= datetime.now(UTC) + timedelta(days=1):
        raise ValueError("the time is out of range")
    return value


Number = Annotated[
    Decimal,
    BeforeValidator(_text_only),
    Field(max_digits=20, decimal_places=8, allow_inf_nan=False, le=LIMIT, ge=-LIMIT),
    # only text is taken, so the schema an agent reads says text
    WithJsonSchema({"type": "string", "description": 'A number as text, e.g. "12.5"'}),
]
Positive = Annotated[Number, Field(gt=0)]
When = Annotated[AwareDatetime, AfterValidator(_sensible_time)]
Broker = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]{1,20}$")]
Account = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,32}$")]
Symbol = Annotated[str, StringConstraints(to_upper=True, pattern=r"^[A-Za-z0-9. ]{1,20}$")]
Reference = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._:-]{1,80}$")]
SetupName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=60),
    AfterValidator(no_nul),
]
Reason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    AfterValidator(no_nul),
]
Notes = Annotated[str, StringConstraints(max_length=10000), AfterValidator(no_nul)]


class Input(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class NewFill(Input):
    broker: Broker
    account: Account
    symbol: Symbol
    instrument_type: Literal["STK", "ETF"] = "STK"
    side: Literal["buy", "sell"]
    quantity: Positive
    price: Positive
    commission: Number = Decimal(0)
    currency: Literal["USD"] = "USD"
    executed_at: When
    order_ref: Reference | None = None
    confirm_duplicate: bool = False
    confirm_split: bool = False


class Adjustment(Input):
    quantity: Positive | None = None
    price: Positive | None = None
    commission: Number | None = None
    executed_at: When | None = None
    reason: Reason

    @model_validator(mode="after")
    def _changes_something(self):
        if all(v is None for v in (self.quantity, self.price, self.commission, self.executed_at)):
            raise ValueError("nothing to change")
        return self


class TradeChange(Input):
    setup_id: UUID | None = None
    no_plan: bool = False
    notes: Notes = ""
    exit_reason_id: UUID | None = None
    mistake_tag_ids: Annotated[list[UUID], Field(max_length=100)] = []
    lesson: Notes = ""
    # "I looked again": records the executions as they are now and changes nothing else
    reviewed: Literal[True] = True


class Void(Input):
    reason: Reason


class Merge(Input):
    """Entries of one trade to become one (TRD-P1-001)."""

    tranche_ids: Annotated[list[UUID], Field(min_length=2, max_length=50)]


class Split(Input):
    """Opening fills of one entry to move to a new add (TRD-P1-001)."""

    fill_ids: Annotated[list[UUID], Field(max_length=500)]


class NewStop(Input):
    price: Positive
    at: When | None = None


class Correction(Input):
    price: Positive
    reason: Reason


class NewSetup(Input):
    name: SetupName


class SetupChange(Input):
    name: SetupName | None = None
    retired: bool | None = None
