"""Puts the stored records together, one account at a time. Each table is read once."""

from dataclasses import dataclass, field
from decimal import Decimal

from app.journal import store
from app.journal.grouping import group
from app.journal.models import BorrowFeeRow, FillRecord
from app.ledger import items
from app.ledger.balance import ZERO, Book, balance, rate, usd_of
from app.ledger.returns import returns
from app.sync.models import AccountValue, PositionRow, RateRow

TOLERANCE = Decimal("1.00")
# more than this much of the first value, beyond what the app can explain, was there before
UNEXPLAINED_START = Decimal("0.01")


@dataclass
class Account:
    broker: str
    account: str
    book: Book = field(default_factory=Book)
    values: list = field(default_factory=list)  # the broker's daily values, any currency
    questions: int = 0
    duplicates: int = 0  # executions that look entered by hand and synced
    restated: int = 0  # synced items that no longer look like the one said to be the same

    def dollars(self):
        return sorted((v for v in self.values if v.currency == "USD"), key=lambda v: v.day)

    def flows(self):
        """Deposits and withdrawals in dollars."""
        found = []
        for item in self.book.items:
            legs = usd_of(item, self.book.rates)
            if item.kind in ("deposit", "withdrawal") and legs:
                found.append((item.arrived, sum((u for _, _, u in legs), ZERO)))
        return found

    def on(self, day, value=None):
        accruals = (value.dividend_accrual, value.interest_accrual) if value else (None, None)
        return balance(self.book, day, *accruals)

    def points(self):
        values = self.dollars()
        return returns(
            [(v.day, v.total) for v in values], self.flows(), self._started_with_money(values)
        )

    def _started_with_money(self, values):
        """Does the first value with money in it hold more than the app can account for?"""
        first = next((v for v in values if v.total), None)
        mine = first and self.on(first.day, first).value
        if mine is None:
            return False
        return first.total - mine > max(TOLERANCE, abs(first.total) * UNEXPLAINED_START)

    def unconfirmed(self):
        """Money in or out that only the user says, where the broker's values are known."""
        if not self.dollars():
            return []
        return [
            i
            for i in self.book.items
            if i.source == "manual" and i.kind in ("deposit", "withdrawal")
        ]

    def days(self):
        """[(point of the return, the app's balance that day, its difference)]."""
        by_day = {v.day: v for v in self.dollars()}
        found = []
        for point in self.points():
            mine = self.on(point.day, by_day[point.day])
            difference = None if mine.value is None else mine.value - point.value
            found.append((point, mine, difference))
        return found


def load(db, owner_id):
    """Return (cash items, unanswered questions, accounts, currency rates)."""
    listed, questions = items.load(db, owner_id)
    accounts = {}

    def mine(broker, account):
        key = (broker, account)
        if key not in accounts:
            accounts[key] = Account(broker, account)
        return accounts[key]

    records = db.scalars(store.owned(FillRecord, owner_id)).all()
    adjustments = store.adjustments_by_fill(db, owner_id)
    counted = {r.id: store.as_fill(r, adjustments.get(r.id, ())) for r in records}
    fills = list(counted.values())
    for manual, _ in store.duplicates(records, counted):
        mine(manual.broker, manual.account).duplicates += 1
    trades, _ = group(fills)
    for fill in fills:
        mine(fill.broker, fill.account).book.fills.append(fill)
    for trade in trades:
        mine(trade.broker, trade.account).book.trades.append(trade)
    for item in listed:
        if item.counted:
            mine(item.broker, item.account).book.items.append(item)
    for row in db.scalars(store.owned(BorrowFeeRow, owner_id)):
        mine(row.broker, row.account).book.borrow.append((row.fee_date, row.amount))
    for row in db.scalars(store.owned(PositionRow, owner_id)):
        mine(row.broker, row.account).book.marks[row.day, row.symbol] = row.mark_price
    for row in db.scalars(store.owned(AccountValue, owner_id)):
        mine(row.broker, row.account).values.append(row)
    rates = {}
    for row in db.scalars(store.owned(RateRow, owner_id)):
        rates.setdefault(row.currency, {})[row.day] = row.to_usd
    for account in accounts.values():
        account.book.rates = rates
    for manual, _ in questions:
        mine(manual.broker, manual.account).questions += 1
    for broker, account in items.restated(db, owner_id, listed):
        mine(broker, account).restated += 1
    return listed, questions, [accounts[key] for key in sorted(accounts)], rates


def in_euros(account, value, day):
    found = rate(account.book.rates, "EUR", day)
    return None if value is None or not found else value / found
