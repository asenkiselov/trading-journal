"""Shares, risk and R levels of a plan (PLAN-P0-004).

Shares = floor(min(value x risk% / |entry - stop|, value x position% / entry))
"""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

ZERO = Decimal(0)


class WrongSide(ValueError):
    pass


@dataclass(frozen=True)
class Sizing:
    shares: int | None
    risk: Decimal | None
    position: Decimal | None
    target_2r: Decimal
    target_3r: Decimal
    reason: str | None


# no real order is this large; beyond it the figures are a slip, and could not be stored
MOST_SHARES = 10**12


def _floor(*parts, by):
    """floor(product of `parts` / `by`), exactly: Decimal would round to 28 digits first."""
    top = Fraction(1)
    for part in parts:
        top *= Fraction(part)
    return int(top // Fraction(by))


def size(value, risk_pct, position_pct, entry, stop, direction):
    """`risk_pct` and `position_pct` are percentages of `value`; None when not set."""
    if (direction == "long" and stop >= entry) or (direction == "short" and stop <= entry):
        raise WrongSide("the stop must be below the entry for a long, above it for a short")
    per_share = abs(entry - stop)
    targets = entry + 2 * (entry - stop), entry + 3 * (entry - stop)
    if value is None or value <= 0:
        return Sizing(None, None, None, *targets, "cannot evaluate: no account value")
    caps = []
    if risk_pct is not None:
        caps.append(
            (
                _floor(value, risk_pct, by=100 * per_share),
                "the stop is too wide for the risk budget",
            )
        )
    if position_pct is not None:
        caps.append(
            (
                _floor(value, position_pct, by=100 * entry),
                "the entry price is too high for the position size limit",
            )
        )
    if not caps:
        return Sizing(None, None, None, *targets, "no limits")
    shares, why = min(caps)
    if shares > MOST_SHARES:
        return Sizing(None, None, None, *targets, "the size is too large; check the prices")
    reason = why if shares == 0 else None
    return Sizing(shares, shares * per_share, shares * entry, *targets, reason)
