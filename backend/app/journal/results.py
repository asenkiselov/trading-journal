"""Profit and loss, risk and R for a grouped trade (spec 1 section 8).

Pure and exact: values are rounded only for display.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

from app.journal.grouping import share, trade_date

ZERO = Decimal(0)
# shares stay borrowed until the buy-back settles: at most this long, over a long weekend
SETTLEMENT = timedelta(days=4)
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Stop:
    kind: str  # "original", "move" or "correction"
    price: Decimal
    effective_at: datetime
    confirmed: bool = True
    estimated: bool = False


@dataclass(frozen=True)
class BorrowFee:
    broker: str
    account: str
    symbol: str
    fee_date: date
    amount: Decimal  # a cost is positive


@dataclass
class TrancheResult:
    key: str
    quantity: Decimal
    open_quantity: Decimal
    avg_entry: Decimal
    gross: Decimal
    fees: Decimal
    net: Decimal
    original_stop: Decimal | None
    current_stop: Decimal | None
    stop_confirmed: bool
    estimated: bool
    risk: Decimal | None
    error: str | None
    r: Decimal | None = None
    net_cents: Decimal = ZERO


@dataclass
class TradeResult:
    quantity: Decimal
    open_quantity: Decimal
    avg_entry: Decimal
    avg_exit: Decimal | None
    cost: Decimal  # what the entries were bought or sold for
    gross: Decimal
    fees: Decimal
    net: Decimal
    net_cents: Decimal
    risk: Decimal | None
    r: Decimal | None
    pnl_percent: Decimal
    result: str  # "win", "loss", "be" or "open"
    hold_days: int | None
    needs_review: bool
    error: str | None
    tranches: list[TrancheResult]


def cents(values):
    """Round to cents so that the parts still add up to the rounded total."""
    if not values:
        return []
    target = sum(values, ZERO).quantize(CENT, ROUND_HALF_UP)
    rounded = [v.quantize(CENT, ROUND_FLOOR) for v in values]
    missing = int((target - sum(rounded, ZERO)) / CENT)
    largest = sorted(range(len(values)), key=lambda i: rounded[i] - values[i])
    for index in largest[:missing]:
        rounded[index] += CENT
    return rounded


def _latest_move(stops):
    """By the time the stop was moved, which the user may give afterwards."""
    found = sorted((s for s in stops if s.kind == "move"), key=lambda s: s.effective_at)
    return found[-1] if found else None


def effective_original(stops):
    """The correction entered last, else the first original; `stops` is in order of entry."""
    for kind in ("correction", "original"):
        found = [s for s in stops if s.kind == kind]
        if found:
            return found[-1]
    return None


def _tranche(trade, tranche, stops, borrow):
    long = trade.direction == "long"
    quantity = tranche.quantity
    value = sum((e.quantity * e.price for e in tranche.entries), ZERO)
    gross = sum(
        (
            (m.exit_price - m.entry_price if long else m.entry_price - m.exit_price) * m.quantity
            for m in tranche.matches
        ),
        ZERO,
    )
    fees = (
        sum((e.commission for e in tranche.entries), ZERO)
        + sum((m.exit_commission for m in tranche.matches), ZERO)
        + borrow
    )
    original = effective_original(stops)
    moved = _latest_move(stops)
    current = moved or original
    risk = error = None
    if original:
        # (average entry - stop) x shares, written so that nothing is divided
        risk = value - original.price * quantity
        if not long:
            risk = -risk
        if risk <= 0:
            side = "below" if long else "above"
            risk, error = None, f"The stop must be {side} the entry price."
    return TrancheResult(
        key=tranche.key,
        quantity=quantity,
        open_quantity=tranche.open_quantity,
        avg_entry=value / quantity,
        gross=gross,
        fees=fees,
        net=gross - fees,
        original_stop=original.price if original else None,
        current_stop=current.price if current else None,
        stop_confirmed=bool(original and original.confirmed),
        estimated=bool(original and original.estimated),
        risk=risk,
        error=error,
    )


def evaluate(trade, stops, *, has_setup=False, no_plan=False, conflict=False, borrow=None):
    """`stops` maps a tranche key to its stop history; `borrow` to its borrow fee."""
    borrow = borrow or {}
    parts = [
        _tranche(trade, t, stops.get(t.key, []), borrow.get(t.key, ZERO)) for t in trade.tranches
    ]
    quantity = sum((p.quantity for p in parts), ZERO)
    value = sum((e.quantity * e.price for t in trade.tranches for e in t.entries), ZERO)
    exits = [m for t in trade.tranches for m in t.matches]
    exited = sum((m.quantity for m in exits), ZERO)
    gross = sum((p.gross for p in parts), ZERO)
    fees = sum((p.fees for p in parts), ZERO)
    net = gross - fees
    error = next((p.error for p in parts if p.error), None)
    needs_review = (
        not (has_setup or no_plan)
        or not all(p.stop_confirmed for p in parts)
        or conflict
        or error is not None
    )
    risk = None
    if all(p.risk is not None for p in parts):
        risk = sum((p.risk for p in parts), ZERO)
    scored = not needs_review and not trade.is_open and not any(p.estimated for p in parts)
    for part, rounded in zip(parts, cents([p.net for p in parts]), strict=True):
        part.net_cents = rounded
        if scored:
            part.r = part.net / part.risk
    net_cents = cents([net])[0]
    if trade.is_open:
        result, hold_days = "open", None
    else:
        # decided on the net as shown, so a trade that shows 0.00 is break-even (D9a-3)
        result = "win" if net_cents > 0 else "loss" if net_cents < 0 else "be"
        hold_days = (trade_date(trade.closed_at) - trade_date(trade.opened_at)).days
    return TradeResult(
        quantity=quantity,
        open_quantity=trade.open_quantity,
        avg_entry=value / quantity,
        cost=value,
        avg_exit=sum((m.quantity * m.exit_price for m in exits), ZERO) / exited if exited else None,
        gross=gross,
        fees=fees,
        net=net,
        net_cents=net_cents,
        risk=risk,
        r=net / risk if scored else None,
        pnl_percent=gross / value,
        result=result,
        hold_days=hold_days,
        needs_review=needs_review,
        error=error,
        tranches=parts,
    )


def _held(tranche, day):
    entered = sum((e.quantity for e in tranche.entries if trade_date(e.at) <= day), ZERO)
    exited = sum((m.quantity for m in tranche.matches if trade_date(m.at) <= day), ZERO)
    return entered, entered - exited


def _not_yet_settled(shorts, day):
    """The short closed just before `day`, whose buy-back may still be settling."""
    recent = [c for c in shorts if day - trade_date(c[1].closed_at) <= SETTLEMENT]
    return sorted(recent, key=lambda c: c[1].closed_at, reverse=True)[:1]


def assign_borrow_fees(trades, fees):
    """Return ({(trade index, tranche key): amount}, fees with no matching short)."""
    shares, unassigned = {}, []
    for fee in fees:
        day = fee.fee_date
        shorts = [
            (index, trade)
            for index, trade in enumerate(trades)
            if trade.direction == "short"
            and (trade.broker, trade.account, trade.symbol) == (fee.broker, fee.account, fee.symbol)
            and trade_date(trade.opened_at) <= day
        ]
        candidates = [
            c for c in shorts if c[1].is_open or day <= trade_date(c[1].closed_at)
        ] or _not_yet_settled(shorts, day)
        if not candidates:
            unassigned.append(fee)
            continue
        # prefer a short still held at the end of that day, else one closed during it
        index, trade = next(
            (c for c in candidates if any(_held(t, day)[1] for t in c[1].tranches)), candidates[0]
        )
        which = 1 if any(_held(t, day)[1] for t in trade.tranches) else 0
        weights = [(t.key, _held(t, day)[which]) for t in trade.tranches]
        weights = [(key, w) for key, w in weights if w]
        total, left = sum(w for _, w in weights), fee.amount
        for position, (key, weight) in enumerate(weights):
            amount = left if position == len(weights) - 1 else share(fee.amount, weight, total)
            left -= amount
            shares[index, key] = shares.get((index, key), ZERO) + amount
    return shares, unassigned
