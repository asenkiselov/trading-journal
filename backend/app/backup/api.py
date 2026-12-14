"""What the screens are told about backups (SYNC-P0-020). No folder, no passphrase."""

from datetime import timedelta

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.backup.models import BackupRun
from app.journal.deps import Db
from app.models import now

router = APIRouter(prefix="/api/backup")
OVERDUE = timedelta(days=2)


@router.get("/status")
def read_status(request: Request, db: Db):
    settings = request.app.state.settings
    # the real copy is expected to have backups, whether or not they were set up
    enabled = settings.env_name == "real" or settings.backup_dir is not None
    runs = select(BackupRun).order_by(BackupRun.started_at.desc())
    good = db.scalar(runs.where(BackupRun.status == "ok").limit(1))
    last = db.scalar(runs.where(BackupRun.status != "running").limit(1))
    saved = db.scalar(runs.where(BackupRun.status.in_(["ok", "partial"])).limit(1))
    overdue = (
        settings.backup_dir is None
        or not good
        or now() - good.finished_at > OVERDUE
        or saved.status == "partial"
    )
    return {
        "enabled": enabled,
        "overdue": enabled and overdue,
        "lastSuccess": good.finished_at.isoformat() if good else None,
        "lastSize": good.size if good else None,
        "lastError": last.error if last else None,
    }
