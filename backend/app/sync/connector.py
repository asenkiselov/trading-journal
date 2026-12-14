"""What any broker connector returns, so the journal never sees broker-specific fields (D-013).

Quantities of fills are positive; positions are negative for shorts; a commission or
borrow fee that costs money is positive; instants carry a time zone.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

# the currencies a cash item may be in; their rates are kept from every report
CURRENCIES = tuple("USD EUR GBP CHF CAD AUD JPY HKD SEK NOK DKK PLN BGN".split())


class SyncError(Exception):
    """Plain words, safe to store and show: never a token or an address."""


class AuthError(SyncError):
    """The token is missing, wrong or expired."""


class NotAvailable(SyncError):
    """The broker has no statement for the days asked for, at least not yet."""


class ReportError(SyncError):
    """The downloaded report cannot be used."""


@dataclass(frozen=True)
class ReportFill:
    account: str
    execution_ref: str
    order_ref: str | None
    symbol: str
    instrument_type: str  # STK and ETF are scored; anything else is only kept
    side: str
    quantity: Decimal
    price: Decimal
    commission: Decimal
    currency: str
    executed_at: datetime
    report_day: date  # the broker day whose report holds it
    series: str | None = None  # the reference shared by the broker's revisions of one execution


@dataclass(frozen=True)
class CashItem:
    account: str
    reference: str
    # deposit, withdrawal, dividend, tax, interest, fx, fee or other; "borrow" is a charge
    # for borrowing stock, which the borrow fees of trades already count
    kind: str
    day: date
    amount: Decimal
    currency: str
    rate_to_usd: Decimal | None = None
    symbol: str = ""
    description: str = ""
    other_amount: Decimal | None = None  # the other side of a currency conversion
    other_currency: str | None = None
    fee: Decimal | None = None
    report_day: date | None = None
    fee_currency: str | None = None


@dataclass(frozen=True)
class BorrowFee:
    account: str
    symbol: str
    day: date
    amount: Decimal


@dataclass(frozen=True)
class Position:
    account: str
    day: date
    symbol: str
    quantity: Decimal
    mark_price: Decimal


@dataclass(frozen=True)
class AccountValue:
    account: str
    day: date
    total: Decimal
    cash: Decimal
    stock: Decimal
    currency: str
    # owed to or by the account and not yet paid; None when the report does not say
    dividend_accrual: Decimal | None = None
    interest_accrual: Decimal | None = None


@dataclass(frozen=True)
class Rate:
    currency: str
    day: date
    to_usd: Decimal


@dataclass
class Report:
    accounts: list[str]
    period_from: date
    period_to: date
    generated_at: datetime
    fills: list[ReportFill] = field(default_factory=list)
    cash: list[CashItem] = field(default_factory=list)
    borrow: list[BorrowFee] = field(default_factory=list)
    positions: list[Position] = field(default_factory=list)
    values: list[AccountValue] = field(default_factory=list)
    rates: list[Rate] = field(default_factory=list)
    cancelled: list[tuple[str, str]] = field(default_factory=list)  # (account, execution_ref)
    cancelled_cash: list[tuple[str, str]] = field(default_factory=list)  # (account, reference)
    skipped: list[str] = field(default_factory=list)


class Connector(Protocol):
    broker: str
    needs_token: bool

    def download(self, token: str, query_id: str, date_from: date, date_to: date) -> bytes: ...

    def parse(self, raw: bytes) -> Report: ...
