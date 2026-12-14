"""The limits of one tier, and which saved set is in force at an instant (RUL-P0-015)."""

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, Field

from app.journal.schemas import Input


def _whole(value):
    if not isinstance(value, str) or not (value.isascii() and value.isdigit() and len(value) < 5):
        raise ValueError("send a whole number as text")
    return value


def _plain(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,3}(\.[0-9]{1,8})?", value):
        raise ValueError("send a plain number as text")
    return value


# a limit that is None is not set: nothing is checked against it
Percent = Annotated[Decimal, BeforeValidator(_plain), Field(ge=0, le=100)] | None
Count = Annotated[int, BeforeValidator(_whole), Field(ge=0, le=1000)] | None


class Tier(Input):
    """Percentages of the account value (the stop distance: of the entry price), and counts."""

    risk_per_trade: Percent
    new_trades_per_day: Count
    open_positions: Count
    positions_per_sector: Count
    total_open_risk: Percent
    stop_distance: Percent
    position_size: Percent
    loss_per_day: Percent
    loss_per_week: Percent
    loss_per_month: Percent


BLANK = Tier(**dict.fromkeys(Tier.model_fields))


@dataclass(frozen=True)
class Saved:
    at: datetime
    tier: Tier  # the one that was active


class LimitHistory:
    def __init__(self, saved):
        """`saved` is in the order of saving."""
        self.saved = list(saved)

    def in_force(self, at):
        """(limits, retrospective). Before the first save the current limits stand in."""
        earlier = [s for s in self.saved if s.at < at]
        if earlier:
            return earlier[-1].tier, False
        return (self.saved[-1].tier if self.saved else BLANK), True


def as_text(tier):
    """The limits as they are stored and sent: text, or None."""

    def text(value):
        if isinstance(value, Decimal):
            return f"{value.normalize():f}"
        return None if value is None else str(value)

    return {name: text(value) for name, value in tier.model_dump(by_alias=True).items()}
