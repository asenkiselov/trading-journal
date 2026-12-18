"""One sync: download, keep what arrived, then apply it all in one transaction."""

import logging
import time
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import secrets
from app.journal.grouping import EASTERN
from app.models import now
from app.rules import breaks
from app.storage import LocalStorage
from app.sync.apply import apply, record_report
from app.sync.connector import AuthError, NotAvailable, SyncError
from app.sync.fake import FakeConnector
from app.sync.ibkr import IbkrConnector
from app.sync.models import ConnectionRow, SyncRun

OVERLAP = timedelta(days=5)
LONGEST = timedelta(days=364)  # IBKR gives at most 365 days in one report
BETWEEN_REQUESTS = 6
STEPS_BACK = 7  # days to try when the last days asked for have no statement yet
SHORTEST = timedelta(days=13)  # a piece of only a weekend or holiday has no statements
log = logging.getLogger(__name__)


def connector_for(settings):
    """Only the real copy ever talks to a broker."""
    return IbkrConnector() if settings.env_name == "real" else FakeConnector()


def today():
    return datetime.now(EASTERN).date()


def run_sync(engine, settings, connection_id, connector=None, today=None, pause=time.sleep):
    """Return "ok" or "failed", or None when this connection is already syncing."""
    connector = connector or connector_for(settings)
    key = func.hashtextextended(f"sync:{connection_id}", 0)
    with engine.connect() as guard:
        got = guard.execute(select(func.pg_try_advisory_lock(key))).scalar()
        guard.commit()
        if not got:
            return None
        try:
            outcome = _locked(engine, settings, connection_id, connector, today, pause)
            if outcome == "ok":
                _check_rules(engine, connection_id)
            return outcome
        finally:
            guard.execute(select(func.pg_advisory_unlock(key)))
            guard.commit()


def _check_rules(engine, connection_id):
    """In its own transaction: what arrived is kept, whatever happens here."""
    try:
        with Session(engine) as db:
            breaks.refresh_one(db, db.get(ConnectionRow, connection_id).owner_id)
    except Exception as error:
        log.warning("The rules could not be checked (%s).", type(error).__name__)


def _start(db, connection):
    """Record the new run; one left "running" by a crash is closed first."""
    mine = select(SyncRun).where(SyncRun.connection_id == connection.id)
    for stale in db.scalars(mine.where(SyncRun.status == "running")):
        stale.status, stale.error = "failed", "The sync was interrupted. Nothing was changed."
    # a loaded file may cover any period, so only the service's own runs say where to go on
    service = mine.where(SyncRun.status == "ok", SyncRun.source == "service")
    good = db.scalars(service.order_by(SyncRun.started_at.desc())).all()
    start = connection.history_start
    loaded = [r.requested_from for r in good if r.requested_from]
    # a history start moved earlier than anything asked for so far means: load it all again
    if good and not (loaded and start < min(loaded)):
        start = max(start, good[0].period_to - OVERLAP)
    run = SyncRun(
        owner_id=connection.owner_id,
        connection_id=connection.id,
        started_at=now(),
        status="running",
        requested_from=start,
    )
    db.add(run)
    db.commit()
    return run, start


def _statement(connector, token, query_id, start, stop, pause):
    """Return (report, its last day asked for).

    The broker refuses a period ending on a day it has no statement for, such as one not
    finished yet or one without trading, so earlier days are tried.
    """
    for back in range(STEPS_BACK + 1):
        last = stop - timedelta(days=back)
        if back and connector.needs_token:
            pause(BETWEEN_REQUESTS)
        try:
            return connector.download(token, query_id, start, last), last
        except NotAvailable:
            if back == STEPS_BACK or last <= start:
                raise


def _download(settings, connection, connector, start, end, pause):
    token = ""
    if connector.needs_token:
        token = secrets.from_settings(settings).get(f"{connector.broker}-flex")
    storage = LocalStorage(settings.data_dir)
    reports = []
    while True:
        stop = min(start + LONGEST, end)
        final = stop >= end  # stepping back from the last piece leaves nothing more to ask
        raw, stop = _statement(connector, token, connection.query_id, start, stop, pause)
        # kept before it is read, so an unreadable report can still be looked at
        path, digest = storage.save("reports", raw, ".xml")
        reports.append((connector.parse(raw), path, digest))
        if final:
            return reports
        # overlapping is harmless; a tiny last piece is not
        start = min(stop + timedelta(days=1), end - SHORTEST)
        if connector.needs_token:
            pause(BETWEEN_REQUESTS)


def load_reports(db, run, broker, reports):
    """Apply [(report, path, digest)] and fill in the run; the caller commits."""
    counts, skipped = {}, []
    for report, path, digest in reports:
        for name, count in apply(db, run.owner_id, broker, report).items():
            counts[name] = counts.get(name, 0) + count
        record_report(db, run.owner_id, broker, report, path, digest)
        db.flush()
        skipped += report.skipped
    run.status, run.finished_at = "ok", now()
    run.period_from = min(r.period_from for r, _, _ in reports)
    run.period_to = max(r.period_to for r, _, _ in reports)
    run.counts, run.skipped = counts, sorted(set(skipped)) or None


def _locked(engine, settings, connection_id, connector, day, pause):
    with Session(engine) as db:
        connection = db.get(ConnectionRow, connection_id)
        run, start = _start(db, connection)
        run_id = run.id
        try:
            end = max(day or today(), start)
            reports = _download(settings, connection, connector, start, end, pause)
            load_reports(db, run, connection.broker, reports)
            db.commit()
            return "ok"
        except Exception as error:
            db.rollback()
            auth = isinstance(error, AuthError | secrets.SecretError)
            if isinstance(error, SyncError | secrets.SecretError):
                message = str(error)
            else:
                # the text of an unexpected error could repeat data, so only its kind is kept
                message = f"Sync failed ({type(error).__name__}). Nothing was changed."
            log.warning("Sync failed: %s", message)
            run = db.get(SyncRun, run_id)
            run.status, run.finished_at = "failed", now()
            run.error, run.auth_failed = message[:500], auth
            db.commit()
            return "failed"
