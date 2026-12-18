"""The one process that syncs by itself: python -m app.sync.worker

What is due is worked out from the stored runs, so stopping it loses nothing.
"""

import logging
import sys
import threading
import time
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backup.run import run_if_due
from app.db import make_engine
from app.models import now
from app.rules.breaks import refresh_everyone
from app.settings import Settings, SettingsError
from app.sync.models import ConnectionRow, SyncRun
from app.sync.reread import reread
from app.sync.run import run_sync

EVERY = timedelta(hours=24)
AFTER_FAILURE = timedelta(hours=1)
CHECK_SECONDS = 30
log = logging.getLogger(__name__)


def due(connection, runs, moment, starting=False):
    ordered = sorted(runs, key=lambda r: r.started_at)
    if starting or not ordered:
        return True
    last = ordered[-1]
    if connection.requested_at and connection.requested_at > last.started_at:
        return True
    if last.auth_failed:
        return False  # trying again with the same token cannot work
    good = [r for r in ordered if r.status == "ok"]
    stale = not good or moment - good[-1].started_at >= EVERY
    return stale and moment - last.started_at >= AFTER_FAILURE


def tick(engine, settings, connector=None, starting=False):
    with Session(engine) as db:
        wanted = []
        for connection in db.scalars(select(ConnectionRow)):
            runs = db.scalars(
                select(SyncRun)
                # a loaded file is not one of the service's syncs (SYNC-P1-001)
                .where(SyncRun.connection_id == connection.id, SyncRun.source == "service")
                .order_by(SyncRun.started_at.desc())
                .limit(50)
            ).all()
            if due(connection, runs, now(), starting):
                wanted.append(connection.id)
    for connection_id in wanted:
        run_sync(engine, settings, connection_id, connector)


def back_up(engine, settings):
    """Never gets in the way of syncing."""
    if not settings.backup_dir:
        return
    try:
        if run_if_due(engine, settings) in ("failed", "partial"):
            log.warning("The backup had a problem. The Sync screen says what.")
    except Exception as error:
        log.warning("Backup check failed (%s); trying again.", type(error).__name__)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        settings = Settings.load()
    except SettingsError as error:
        print(error, file=sys.stderr)
        return 1
    engine = make_engine(settings)
    starting, backup = True, None
    try:
        reread(engine, settings)
    except Exception as error:
        log.warning("Reading stored reports again failed (%s).", type(error).__name__)
    try:
        refresh_everyone(engine)
    except Exception as error:
        log.warning("Checking the rules failed (%s).", type(error).__name__)
    try:
        while True:
            try:
                tick(engine, settings, starting=starting)
                starting = False
            except Exception as error:
                log.warning("Sync check failed (%s); trying again.", type(error).__name__)
            # beside syncing, so that a slow or stuck Drive folder cannot stop it
            if not backup or not backup.is_alive():
                backup = threading.Thread(target=back_up, args=(engine, settings), daemon=True)
                backup.start()
            time.sleep(CHECK_SECONDS)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
