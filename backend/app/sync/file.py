"""A downloaded Flex file, loaded as a sync would load it (SYNC-P1-001; D10db-1, D10db-2).

The file is kept first, then read by the same reader and applied by the same code in one
transaction, and recorded as a sync run whose source is "file". A failure changes nothing in the
journal and is recorded as a failed run, with a message that repeats nothing of the file.
A file run never stands for the service's own syncs: where the next sync starts, when the worker
syncs again and when the rules take a day as complete go by service runs only.
"""

from fastapi import HTTPException
from sqlalchemy import func, select

from app.journal import store
from app.models import now
from app.rules import breaks
from app.storage import LocalStorage
from app.sync.connector import ReportError
from app.sync.ibkr.report import parse
from app.sync.models import RawReport, SyncRun
from app.sync.run import load_reports

MAX_BYTES = 20 * 1024 * 1024
BUSY = "A sync is running; load the file when it is done."
OTHER_ACCOUNT = "The file is for an account the app holds no reports for."
MIXED = "The file has lines for an account its statements do not name."


def _held(db, owner_id, broker):
    """The accounts the app already holds reports for."""
    query = store.owned(RawReport, owner_id).where(RawReport.broker == broker)
    return {account for row in db.scalars(query) for account in row.accounts}


def _accounts_of(report):
    """Every account any line of the report is for, not only its statements'."""
    found = set()
    for part in (report.fills, report.cash, report.borrow, report.positions, report.values):
        found |= {line.account for line in part}
    found |= {account for account, _ in report.cancelled + report.cancelled_cash}
    return found


def _check_accounts(db, owner_id, broker, report):
    # messages name no account: they would repeat what the file says
    if not _accounts_of(report) <= set(report.accounts):
        raise ReportError(MIXED)
    held = _held(db, owner_id, broker)
    if held and not set(report.accounts) <= held:
        raise ReportError(OTHER_ACCOUNT)


def _not_syncing(db, connection):
    """The sync's own lock on this connection, held until the transaction ends."""
    key = func.hashtextextended(f"sync:{connection.id}", 0)
    if not db.scalar(select(func.pg_try_advisory_xact_lock(key))):
        raise HTTPException(409, BUSY)


def _failed(db, connection, started, message):
    db.rollback()
    store.lock(db, connection.owner_id)
    db.add(
        SyncRun(
            owner_id=connection.owner_id,
            connection_id=connection.id,
            started_at=started,
            finished_at=now(),
            status="failed",
            source="file",
            error=message[:500],
        )
    )
    db.commit()
    raise HTTPException(422, message[:500])


def load_file(db, settings, connection, raw):
    """Return the run's view; raise HTTPException when the file is refused."""
    owner_id, broker = connection.owner_id, connection.broker
    _not_syncing(db, connection)
    store.lock(db, owner_id)
    started = now()
    # kept before it is read, so an unreadable file can still be looked at
    path, digest = LocalStorage(settings.data_dir).save("reports", raw, ".xml")
    run = SyncRun(
        owner_id=owner_id,
        connection_id=connection.id,
        started_at=started,
        status="running",
        source="file",
    )
    try:
        report = parse(raw)
        _check_accounts(db, owner_id, broker, report)
        db.add(run)
        load_reports(db, run, broker, [(report, path, digest)])
        db.flush()
    except ReportError as error:
        _failed(db, connection, started, str(error))
    except Exception as error:
        # the text of an unexpected error could repeat the file, so only its kind is kept
        kind = type(error).__name__
        _failed(
            db, connection, started, f"The file could not be loaded ({kind}). Nothing was changed."
        )
    breaks.refresh(db, owner_id)  # never undoes the load
    db.commit()
    return {"status": run.status, "counts": run.counts, "skipped": run.skipped or []}
