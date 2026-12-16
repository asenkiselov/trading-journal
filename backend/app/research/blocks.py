"""The drawn parts of a market update (D8bc-1). Each part is optional; anything else is refused.

Numbers come as text, as everywhere in the API. The app works out what it can itself, such as how
far an index is from its 50-day average, so an agent cannot send a figure that disagrees.
"""

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StringConstraints, ValidationError

from app.journal.schemas import Input, Number, Positive, no_nul

Short = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(no_nul),
]
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=40),
    AfterValidator(no_nul),
]
Percent = Annotated[Number, Field(ge=-1000, le=1000)]


def _sensible_day(value):
    if not date(1990, 1, 1) <= value <= date(2100, 1, 1):
        raise ValueError("the date is out of range")
    return value


Day_ = Annotated[date, AfterValidator(_sensible_day)]
Count = Annotated[int, Field(ge=0, le=1000)]


class Gate(Input):
    status: Literal["RED", "YELLOW", "GREEN"]
    weeks: Count | None = None
    to_yellow: Short | None = None
    to_green: Short | None = None


class Index(Input):
    symbol: Name
    close: Positive
    average50: Positive
    slope: Literal["rising", "flat", "falling"]


class State(Input):
    distribution: Literal["NONE", "LIGHT", "HEAVY", "SEVERE"] | None = None
    distribution_days: Count | None = None
    rally_day: Count | None = None
    follow_through: Short | None = None
    exposure: Short | None = None


class Move(Input):
    symbol: Name
    change: Percent


class Day(Input):
    date: Day_
    note: Short | None = None
    moves: list[Move] = Field(min_length=1, max_length=6)


class Sector(Input):
    name: Name
    change: Percent
    mark: Literal["long", "short", "none"] = "none"


class Event(Input):
    date: Day_
    what: Short
    importance: Literal["high", "medium", "low"] = "medium"


class Blocks(Input):
    gate: Gate | None = None
    indexes: list[Index] | None = Field(default=None, max_length=6)
    state: State | None = None
    days: list[Day] | None = Field(default=None, max_length=7)
    sectors: list[Sector] | None = Field(default=None, max_length=20)
    events: list[Event] | None = Field(default=None, max_length=20)


def stored(blocks):
    """What is kept: the parts sent, numbers as text, in the API's spelling."""
    return blocks.model_dump(mode="json", by_alias=True, exclude_none=True)


def shown(blocks):
    """The kept parts that pass today's checks, each index with its distance from its average.

    Parts kept before they were checked (8bb), or that no longer pass, are left out, so a shared
    update can never hand other users something their screens cannot draw.
    """
    if not isinstance(blocks, dict):
        return None
    result = {}
    for name, value in blocks.items():
        try:
            part = Blocks.model_validate({name: value})
        except ValidationError:
            continue
        result |= stored(part)
    if isinstance(result.get("indexes"), list):
        result["indexes"] = [_with_distance(i) for i in result["indexes"]]
    return result or None


def _with_distance(index):
    if not isinstance(index, dict):
        return index
    try:
        close, average = Decimal(index["close"]), Decimal(index["average50"])
        distance = ((close / average - 1) * 100).quantize(Decimal("0.01"))
    except (KeyError, TypeError, InvalidOperation, ZeroDivisionError):
        return index  # kept before parts were checked (8bb): drawn without it
    return index | {"distance": str(distance)}
