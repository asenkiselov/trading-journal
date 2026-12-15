"""The user's list of setups (TRD-P0-009)."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import IntegrityError

from app.journal import schemas, store
from app.journal.deps import Db, Owner, fetch
from app.journal.models import Setup, TradeRow
from app.models import now

router = APIRouter(prefix="/api/setups")


def _view(setup):
    return {"id": str(setup.id), "name": setup.name, "retired": setup.retired_at is not None}


def _save(db, setup):
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "There is already a setup with that name.") from None
    answer = _view(setup)
    db.commit()
    return answer


@router.get("")
def list_setups(db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    query = store.owned(Setup, owner.id).order_by(Setup.name)
    return {"items": [_view(s) for s in db.scalars(query)]}


@router.post("", status_code=201)
def add_setup(body: schemas.NewSetup, db: Db, owner: Owner):
    store.lock(db, owner.id)
    setup = Setup(owner_id=owner.id, name=body.name)
    db.add(setup)
    return _save(db, setup)


@router.patch("/{setup_id}")
def change_setup(setup_id: UUID, body: schemas.SetupChange, db: Db, owner: Owner):
    store.lock(db, owner.id)
    setup = fetch(db, Setup, owner.id, setup_id)
    if body.name is not None:
        setup.name = body.name
    if body.retired is not None:
        setup.retired_at = (setup.retired_at or now()) if body.retired else None
    return _save(db, setup)


@router.delete("/{setup_id}", status_code=204)
def delete_setup(setup_id: UUID, db: Db, owner: Owner):
    store.lock(db, owner.id)
    setup = fetch(db, Setup, owner.id, setup_id)
    if db.scalar(store.owned(TradeRow, owner.id).where(TradeRow.setup_id == setup.id).limit(1)):
        raise HTTPException(409, "Trades use this setup. Retire it instead.")
    # imported here: the plans package builds on the journal, not the other way round
    from app.plans.models import PlanVersion

    if db.scalar(
        store.owned(PlanVersion, owner.id).where(PlanVersion.setup_id == setup.id).limit(1)
    ):
        raise HTTPException(409, "A plan uses this setup. Retire it instead.")
    db.delete(setup)
    db.commit()
