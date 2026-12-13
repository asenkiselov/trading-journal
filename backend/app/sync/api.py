"""Set up and start a sync, and read its status. The token never comes through here."""

from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator

from app.journal import schemas, store
from app.journal.deps import Db, Owner
from app.models import now
from app.sync.models import ConnectionRow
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
