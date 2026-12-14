"""Reads stored reports again for the fields added after they were applied.

Only those fields are written. Fills, trades and what the user added are not touched.
"""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.journal.store import lock, owned
from app.storage import LocalStorage
from app.sync.ibkr.report import parse
from app.sync.models import READER, AccountValue, CashRow, RateRow, RawReport

log = logging.getLogger(__name__)


def reread(engine, settings):
    """Return the names of the reports that could not be read."""
    storage, unreadable = LocalStorage(settings.data_dir), []
    with Session(engine) as db:
        query = select(RawReport.owner_id).where(RawReport.reader_version < READER).distinct()
        for owner_id in db.scalars(query).all():
            lock(db, owner_id)
            older = owned(RawReport, owner_id).where(RawReport.reader_version < READER)
            # oldest first, so that what a newer report says stays
            for record in db.scalars(older.order_by(RawReport.generated_at)).all():
                try:
                    report = parse(storage.read(record.path))
                except Exception as error:
                    if isinstance(error, OSError) and not isinstance(error, FileNotFoundError):
                        # may pass: leave this and later ones for the next start, in order
                        log.warning("Could not open %s; will try again.", record.path)
                        unreadable.append(record.path)
                        break
                    log.warning("Could not read %s again (%s).", record.path, type(error).__name__)
                    unreadable.append(record.path)
                else:
                    _keep(db, owner_id, record.broker, report)
                record.reader_version = READER
            db.commit()
    return unreadable


def _keep(db, owner_id, broker, report):
    rates = {(r.currency, r.day): r for r in db.scalars(owned(RateRow, owner_id))}
    for item in report.rates:
        row = rates.get((item.currency, item.day))
        if row is None:
            row = rates[item.currency, item.day] = RateRow(
                owner_id=owner_id, currency=item.currency, day=item.day
            )
            db.add(row)
        elif report.generated_at < row.reported_at:
            continue
        row.to_usd, row.reported_at = item.to_usd, report.generated_at
    db.flush()
    query = owned(AccountValue, owner_id).where(AccountValue.broker == broker)
    values = {(r.account, r.day): r for r in db.scalars(query)}
    for item in report.values:
        row = values.get((item.account, item.day))
        if row and report.generated_at < row.reported_at:
            continue
        if row and item.dividend_accrual is not None:
            row.dividend_accrual = item.dividend_accrual
        if row and item.interest_accrual is not None:
            row.interest_accrual = item.interest_accrual
    query = owned(CashRow, owner_id).where(CashRow.broker == broker)
    cash = {(r.account, r.reference): r for r in db.scalars(query)}
    for item in report.cash:
        row = cash.get((item.account, item.reference))
        if row and report.generated_at >= row.reported_at:
            row.fee_currency = item.fee_currency
            if item.kind == "borrow":
                row.kind = "borrow"
