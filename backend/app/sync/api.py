"""Set up and start a sync, and read its status. The token never comes through here."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field, field_validator

from app.journal import schemas, store
from app.journal.deps import Db, Owner
from app.models import now
from app.sync import file
from app.sync.models import ConnectionRow, SyncRun
from app.sync.run import today
from app.sync.status import status

router = APIRouter(prefix="/api")
BROKER = "ibkr"


class Connection(schemas.Input):
    query_id: str = Field(pattern=r"^[0-9]{1,20}$")
    history_start: date
    token_expires: date | None = None

    @field_validator("history_start")
    @classmethod
    def _sensible(cls, value):
        if not date(2000, 1, 1) <= value <= today():
            raise ValueError("the date is out of range")
        return value


def find(db, owner_id):
    query = store.owned(ConnectionRow, owner_id).where(ConnectionRow.broker == BROKER)
    return db.scalar(query)


def save(db, owner_id, values: Connection):
    """The caller commits."""
    store.lock(db, owner_id)
    row = find(db, owner_id)
    if not row:
        row = ConnectionRow(owner_id=owner_id, broker=BROKER)
        db.add(row)
    for name, value in values.model_dump().items():
        setattr(row, name, value)
    db.flush()
    return row


def _view(row):
    return Connection.model_validate(row, from_attributes=True).model_dump(
        by_alias=True, mode="json"
    )


def _required(db, owner_id):
    row = find(db, owner_id)
    if not row:
        raise HTTPException(404, "No connection is set up.")
    return row


@router.get("/connections/ibkr")
def read_connection(db: Db, owner: Owner):
    return _view(_required(db, owner.id))


@router.put("/connections/ibkr")
def set_connection(body: Connection, db: Db, owner: Owner):
    answer = _view(save(db, owner.id, body))
    db.commit()
    return answer


@router.post("/sync", status_code=202)
def request_sync(db: Db, owner: Owner):
    """The worker sees the request and syncs. A sync started from `at` on answers it."""
    store.lock(db, owner.id)
    moment = now()
    _required(db, owner.id).requested_at = moment
    db.commit()
    return {"requested": True, "at": moment.isoformat()}


@router.get("/sync/status")
def read_status(db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    return status(db, owner.id, today())


async def _file(request: Request) -> bytes:
    """Stops reading as soon as there is too much, whatever length was announced."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > file.MAX_BYTES:
            raise HTTPException(413, "A Flex file can be at most 20 MB.")
    return bytes(content)


@router.post("/sync/file", status_code=201)
def load_file(request: Request, db: Db, owner: Owner, content: Annotated[bytes, Depends(_file)]):
    """A Flex report downloaded from IBKR, loaded as a sync would load it (SYNC-P1-001)."""
    connection = _required(db, owner.id)
    return file.load_file(db, request.app.state.settings, connection, content)


PAGE = 50


def _run(row):
    return {
        "id": str(row.id),
        "startedAt": row.started_at.isoformat(),
        "finishedAt": row.finished_at.isoformat() if row.finished_at else None,
        "source": row.source,
        "status": row.status,
        "periodFrom": row.period_from.isoformat() if row.period_from else None,
        "periodTo": row.period_to.isoformat() if row.period_to else None,
        "counts": row.counts,
        "skipped": row.skipped or [],
        # stored errors are written to repeat no report content
        "error": row.error,
    }


@router.get("/sync/runs")
def read_runs(db: Db, owner: Owner, page: Annotated[int, Query(ge=1, le=10_000)] = 1):
    """Every sync, newest first, 50 a page (SYNC-P1-002)."""
    store.lock(db, owner.id, shared=True)
    query = store.owned(SyncRun, owner.id).order_by(SyncRun.started_at.desc(), SyncRun.id)
    rows = db.scalars(query.offset((page - 1) * PAGE).limit(PAGE + 1)).all()
    return {"items": [_run(r) for r in rows[:PAGE]], "next": page + 1 if len(rows) > PAGE else None}
