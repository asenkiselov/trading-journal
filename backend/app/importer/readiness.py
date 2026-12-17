"""How ready the app is to be the only record (Phase 10 goal; D10a-4).

Each check says ok, attention or missing, in words. Nothing is blocked by it: retiring the
workbook is the user's decision.
"""

from datetime import datetime, timedelta

from sqlalchemy import select

from app.agents.models import AgentKey
from app.backup.models import BackupRun
from app.journal import store
from app.rules.models import BreakCheck
from app.sync import status as sync_status

BACKUP_AGE = timedelta(days=2)
SYNC_AGE = timedelta(days=2)
AGENT_AGE = timedelta(days=7)


def _check(key, state, text):
    return {"key": key, "state": state, "text": text}


def _plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _accepted(checked, acceptance):
    if not checked.get("uploaded"):
        return _check("accepted", "missing", "Upload the workbook to check it against the app.")
    if not acceptance:
        return _check("accepted", "missing", "The check has not been accepted yet.")
    if not acceptance["current"]:
        return _check(
            "accepted",
            "attention",
            "The last acceptance was for an earlier file or earlier figures. Look again.",
        )
    return _check("accepted", "ok", "Accepted for this file and these figures.")


def _months(checked):
    if not checked.get("uploaded"):
        return _check("months", "missing", "No workbook uploaded.")
    differ = [m for m in checked["months"] if not m["agrees"]]
    if not differ:
        return _check("months", "ok", "Every month agrees.")
    text = f"{_plural(len(differ), 'month')} differ; what differs is listed under each month."
    return _check("months", "attention", text)


def _backup(db, at):
    runs = select(BackupRun).order_by(BackupRun.started_at.desc())
    good = db.scalar(runs.where(BackupRun.status == "ok").limit(1))
    if not good:
        return _check("backup", "missing", "No backup has worked yet.")
    if at - good.finished_at > BACKUP_AGE:
        return _check("backup", "attention", "The last backup that worked is over 2 days old.")
    return _check("backup", "ok", "A backup worked in the last 2 days.")


def _restore():
    # the app keeps no record of restore checks (SYNC-P0-019): the user runs one by hand
    return _check(
        "restore",
        "missing",
        "The app has no record of a restore check. Run “scripts/backup.sh real test” "
        "(see the README) before retiring the workbook.",
    )


def _sync(found, at):
    if not found["connected"] or not found["lastSuccess"]:
        return _check("sync", "missing", "No sync with the broker has worked yet.")
    if found["lastError"]:
        return _check("sync", "attention", "The last sync failed; see the Sync screen.")
    if at - _when(found["lastSuccess"]) > SYNC_AGE:
        return _check("sync", "attention", "The last sync that worked is over 2 days old.")
    return _check("sync", "ok", "A sync worked in the last 2 days.")


def _when(text):
    return datetime.fromisoformat(text)


def _warnings(found):
    if not found["connected"]:
        return _check("syncWarnings", "missing", "No broker connection.")
    # most warnings are lists; the token one is a single notice or nothing
    count = sum(len(v) if isinstance(v, list) else int(bool(v)) for v in found["warnings"].values())
    if count:
        text = f"{_plural(count, 'sync warning')} open; see the Sync screen."
        return _check("syncWarnings", "attention", text)
    return _check("syncWarnings", "ok", "No sync warnings.")


def _rules(db, owner_id):
    check = db.get(BreakCheck, owner_id)
    if not check or not check.checked_at:
        return _check("rules", "missing", "The trades have not been checked against the rules.")
    if check.failed_at:
        return _check("rules", "attention", "The last rule check failed.")
    if check.unknown:
        text = f"{_plural(len(check.unknown), 'trade')} could not be checked for every rule."
        return _check("rules", "attention", text)
    return _check("rules", "ok", "The rule check ran.")


def _agents(db, owner_id, at):
    keys = db.scalars(store.owned(AgentKey, owner_id).where(AgentKey.revoked_at.is_(None))).all()
    if not keys:
        return _check("agents", "missing", "No agent key: the desk plugins do not use the app yet.")
    if not any(k.last_used_at and at - k.last_used_at <= AGENT_AGE for k in keys):
        return _check("agents", "attention", "No agent key was used in the last 7 days.")
    return _check("agents", "ok", "An agent key was used in the last 7 days.")


def build(db, owner_id, at, today, checked, acceptance):
    found = sync_status.status(db, owner_id, today)
    return [
        _accepted(checked, acceptance),
        _months(checked),
        _backup(db, at),
        _restore(),
        _sync(found, at),
        _warnings(found),
        _rules(db, owner_id),
        _agents(db, owner_id, at),
    ]
