"""All cash items of one owner, and which of them count (CAP-P0-001, 004)."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.journal.store import owned
from app.ledger.models import CashMatch, ManualCash
from app.sync.models import CashRow

# typed with the day money was sent, a broker may book it some days later
NEAR = timedelta(days=5)


@dataclass
class Item:
    broker: str
    account: str
    kind: str
    day: date
    amount: Decimal
    currency: str
    source: str  # "ibkr" (or another broker's name) or "manual"
    id: str | None = None  # of a manual item; synced ones cannot be changed
    reference: str | None = None  # of a synced item
    note: str = ""
    symbol: str = ""
    rate_to_usd: Decimal | None = None
    other_amount: Decimal | None = None
    other_currency: str | None = None
    fee: Decimal | None = None
    fee_currency: str | None = None
    voided: bool = False
    counted: bool = True
    # the day the broker added it to the account value, when that is not the item's own
    booked: date | None = None

    @property
    def arrived(self):
        return self.booked or self.day


def _synced(row):
    return Item(
        broker=row.broker,
        account=row.account,
        kind=row.kind,
        day=row.day,
        amount=row.amount,
        currency=row.currency,
        source=row.broker,
        reference=row.reference,
        note=row.description,
        symbol=row.symbol,
        rate_to_usd=row.rate_to_usd,
        other_amount=row.other_amount,
        other_currency=row.other_currency,
        fee=row.fee,
        fee_currency=row.fee_currency,
        booked=row.report_day,
    )


def _manual(row):
    voided = row.voided_at is not None
    return Item(
        broker=row.broker,
        account=row.account,
        kind=row.kind,
        day=row.day,
        amount=row.amount,
        currency=row.currency,
        source="manual",
        id=str(row.id),
        note=row.note,
        voided=voided,
        counted=not voided,
    )


def _alike(one, other):
    """The same money typed and synced, as far as can be told: the user decides."""
    same = lambda i: (i.broker, i.account, i.kind, i.currency, i.amount)  # noqa: E731
    return same(one) == same(other) and abs(one.day - other.day) <= NEAR


def load(db, owner_id):
    """Return (items, questions); a question is (manual item, synced item) not yet answered."""
    synced = [_synced(r) for r in db.scalars(owned(CashRow, owner_id))]
    query = owned(ManualCash, owner_id).order_by(ManualCash.created_at, ManualCash.id)
    manual = [_manual(r) for r in db.scalars(query)]
    answers = {
        (str(m.manual_id), m.reference): m.same for m in db.scalars(owned(CashMatch, owner_id))
    }

    by_reference = {(i.broker, i.account, i.reference): i for i in synced}
    taken = set()  # synced items already said to be one of the manual ones
    live = [i for i in manual if not i.voided]
    for item in live:
        for (manual_id, reference), same in answers.items():
            key = (item.broker, item.account, reference)
            if same and manual_id == item.id and key in by_reference and key not in taken:
                if _alike(by_reference[key], item):
                    taken.add(key)
                    item.counted = False
                    break

    questions, asked = [], set()
    for item in live:
        if not item.counted:
            continue
        near = sorted(by_reference.items(), key=lambda p: (abs(p[1].day - item.day), p[0]))
        for key, other in near:
            if key in taken or key in asked or (item.id, other.reference) in answers:
                continue
            if _alike(other, item):
                questions.append((item, other))
                asked.add(key)
                break
    items = sorted(synced + manual, key=lambda i: (i.day, i.kind, i.amount, i.source), reverse=True)
    return items, questions


def restated(db, owner_id, listed):
    """(broker, account) of each "same money" answer whose two items no longer agree."""
    mine = {i.id: i for i in listed if i.source == "manual" and not i.voided}
    synced = {(i.broker, i.account, i.reference): i for i in listed if i.source != "manual"}
    found = []
    for match in db.scalars(owned(CashMatch, owner_id).where(CashMatch.same)):
        item = mine.get(str(match.manual_id))
        other = item and synced.get((item.broker, item.account, match.reference))
        if other and not _alike(other, item):
            found.append((item.broker, item.account))
    return found
