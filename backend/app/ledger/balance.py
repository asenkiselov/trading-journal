"""What the account holds on a day, worked out from cash items and trades.

Pure: no database, no clock. A figure that cannot be worked out is None, never a guess.
All amounts are in US dollars.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from app.journal.grouping import SCORED_TYPES, trade_date

ZERO = Decimal(0)
# a rate of an earlier day stands in over a weekend or holiday, not longer
STALE = timedelta(days=5)


@dataclass
class Book:
    """Everything about one broker account."""

    items: list = field(default_factory=list)  # counted cash items
    trades: list = field(default_factory=list)
    fills: list = field(default_factory=list)
    borrow: list = field(default_factory=list)  # (day, amount)
    marks: dict = field(default_factory=dict)  # (day, symbol): price
    rates: dict = field(default_factory=dict)  # currency: {day: in US dollars}


@dataclass
class Balance:
    day: date
    cash_items: Decimal  # deposits, withdrawals and the other items
    trading: Decimal  # closed results less every commission and borrow fee
    realized: Decimal
    unrealized: Decimal | None
    dividend_accrual: Decimal | None
    interest_accrual: Decimal | None
    revaluation: Decimal | None
    value: Decimal | None  # what the app says the account is worth
    initial: tuple | None  # (day, amount) of the first deposit
    borrow_fees: Decimal
    borrow_charged: Decimal  # borrow charges in the cash items, left out of the balance
    held_out: list  # items without a rate
    no_mark: list  # symbols held without a price
    unscored: int  # executions the journal does not score


def rate(rates, currency, day):
    if currency == "USD":
        return Decimal(1)
    days = rates.get(currency, {})
    near = [d for d in days if day - STALE <= d <= day]
    return days[max(near)] if near else None


def _legs(item):
    """The amounts that moved, each as (currency, amount)."""
    legs = [(item.currency, item.amount)]
    if item.kind == "fx":
        if item.other_amount is not None:
            legs.append((item.other_currency, item.other_amount))
        if item.fee:
            legs.append((item.fee_currency or "USD", -item.fee))
    return legs


def usd_of(item, rates):
    """[(currency, amount, in US dollars)], or None when a rate is missing."""
    found = []
    for currency, amount in _legs(item):
        # the broker's own rate for this very item comes first
        own = item.rate_to_usd if currency == item.currency != "USD" else None
        value = own or rate(rates, currency, item.day)
        if value is None:
            return None
        found.append((currency, amount, amount * value))
    return found


def _trading(book, day):
    gross = ZERO
    for trade in book.trades:
        sign = 1 if trade.direction == "long" else -1
        for tranche in trade.tranches:
            for match in tranche.matches:
                if trade_date(match.at) <= day:
                    gross += sign * (match.exit_price - match.entry_price) * match.quantity
    commissions = sum(
        (
            f.commission
            for f in book.fills
            if not f.voided
            and f.instrument_type in SCORED_TYPES
            and trade_date(f.executed_at) <= day
        ),
        ZERO,
    )
    fees = sum((amount for d, amount in book.borrow if d <= day), ZERO)
    return gross - commissions - fees, fees


def _unrealized(book, day):
    """Price change of the shares still held, without commissions: those are counted above."""
    total, no_mark = ZERO, set()
    for trade in book.trades:
        shares = cost = ZERO
        for tranche in trade.tranches:
            for entry in tranche.entries:
                if trade_date(entry.at) <= day:
                    shares += entry.quantity
                    cost += entry.quantity * entry.price
            for match in tranche.matches:
                if trade_date(match.at) <= day:
                    shares -= match.quantity
                    cost -= match.quantity * match.entry_price
        if not shares:
            continue
        mark = book.marks.get((day, trade.symbol))
        if mark is None:
            no_mark.add(trade.symbol)
        else:
            total += (mark * shares - cost) * (1 if trade.direction == "long" else -1)
    return (None if no_mark else total), sorted(no_mark)


def balance(book, day, dividend_accrual=None, interest_accrual=None):
    cash = charged = ZERO
    held_out, foreign, initial = [], {}, None
    arrived = sorted((i for i in book.items if i.arrived <= day), key=lambda i: i.arrived)
    for item in arrived:
        legs = usd_of(item, book.rates)
        if item.kind == "borrow":
            charged += -sum((u for _, _, u in legs or []), ZERO)
            continue
        if legs is None:
            held_out.append(item)
            continue
        worth = sum((u for _, _, u in legs), ZERO)
        cash += worth
        if item.kind == "deposit" and initial is None:
            initial = (item.arrived, worth)
        for currency, amount, usd in legs:
            if currency != "USD":
                held, paid = foreign.get(currency, (ZERO, ZERO))
                foreign[currency] = (held + amount, paid + usd)

    revaluation = ZERO
    for currency, (held, paid) in foreign.items():
        now = rate(book.rates, currency, day)
        if now is None and held:
            revaluation = None
            break
        revaluation += (held * now if held else ZERO) - paid

    trading, fees = _trading(book, day)
    unrealized, no_mark = _unrealized(book, day)
    realized = cash + trading
    value = None
    if unrealized is not None and revaluation is not None:
        value = realized + unrealized + revaluation
        value += (dividend_accrual or ZERO) + (interest_accrual or ZERO)
    unscored = sum(
        1
        for f in book.fills
        if not f.voided
        and f.instrument_type not in SCORED_TYPES
        and trade_date(f.executed_at) <= day
    )
    return Balance(
        day=day,
        cash_items=cash,
        trading=trading,
        realized=realized,
        unrealized=unrealized,
        dividend_accrual=dividend_accrual,
        interest_accrual=interest_accrual,
        revaluation=revaluation,
        value=value,
        initial=initial,
        borrow_fees=fees,
        borrow_charged=charged,
        held_out=held_out,
        no_mark=no_mark,
        unscored=unscored,
    )
