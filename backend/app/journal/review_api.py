"""The user's lists of exit reasons and mistake tags (TRD-P0-014)."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import IntegrityError

from app.journal import schemas, store
from app.journal.deps import Db, Owner, fetch
from app.journal.models import ExitReason, MistakeTag, TradeMistakeTag, TradeRow
from app.models import now


def _view(entry):
    return {"id": str(entry.id), "name": entry.name, "retired": entry.retired_at is not None}


def _used(db, owner_id, model, entry_id):
    """Also counts a disagreement that still offers it as a choice."""
    rows = db.scalars(store.owned(TradeRow, owner_id)).all()
    if model is ExitReason:
        offered = any(str(entry_id) in (r.conflict or {}).get("exitReasonId", []) for r in rows)
        return offered or any(r.exit_reason_id == entry_id for r in rows)
    query = store.owned(TradeMistakeTag, owner_id).where(TradeMistakeTag.tag_id == entry_id)
    return db.scalars(query.limit(1)).first() is not None


def _list_router(model, path, what):
    router = APIRouter(prefix=path)

    def save(db, entry):
        try:
            db.flush()
        except IntegrityError:
            raise HTTPException(409, f"There is already a {what} with that name.") from None
        answer = _view(entry)
        db.commit()
        return answer

    @router.get("")
    def list_entries(db: Db, owner: Owner):
        store.lock(db, owner.id, shared=True)
        query = store.owned(model, owner.id).order_by(model.name)
        return {"items": [_view(e) for e in db.scalars(query)]}

    @router.post("", status_code=201)
    def add_entry(body: schemas.NewSetup, db: Db, owner: Owner):
        store.lock(db, owner.id)
        entry = model(owner_id=owner.id, name=body.name)
        db.add(entry)
        return save(db, entry)

    @router.patch("/{entry_id}")
    def change_entry(entry_id: UUID, body: schemas.SetupChange, db: Db, owner: Owner):
        store.lock(db, owner.id)
        entry = fetch(db, model, owner.id, entry_id)
        if body.name is not None:
            entry.name = body.name
        if body.retired is not None:
            entry.retired_at = (entry.retired_at or now()) if body.retired else None
        return save(db, entry)

    @router.delete("/{entry_id}", status_code=204)
    def delete_entry(entry_id: UUID, db: Db, owner: Owner):
        store.lock(db, owner.id)
        entry = fetch(db, model, owner.id, entry_id)
        if _used(db, owner.id, model, entry.id):
            raise HTTPException(409, f"Trades use this {what}. Retire it instead.")
        db.delete(entry)
        db.commit()

    return router


exit_reasons = _list_router(ExitReason, "/api/exit-reasons", "exit reason")
mistake_tags = _list_router(MistakeTag, "/api/mistake-tags", "mistake tag")
