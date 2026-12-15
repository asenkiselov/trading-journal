"""Agent keys (API-P0-002). Only a signed-in user makes or revokes them; the key itself goes to
the secret store (the Keychain on the Mac) and is never returned, shown or logged (D8ba-1)."""

import hashlib
import secrets as random
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func

from app import secrets
from app.agents.models import NAME_PATTERN, AgentKey
from app.journal import store
from app.journal.deps import Db, Owner, fetch

router = APIRouter(prefix="/api/agent-keys")


class KeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=NAME_PATTERN)


def key_hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


def secret_name(owner_id, name):
    # tied to the owner: two users may both call a key "desk"
    return f"agent-{owner_id.hex[:12]}-{name}"


def _store(request):
    return secrets.from_settings(request.app.state.settings)


def _time(value):
    return value and value.isoformat()


def key_view(row, item):
    return {
        "id": str(row.id),
        "name": row.name,
        "author": row.author,
        "prefix": row.prefix,
        "item": item,
        "createdAt": _time(row.created_at),
        "lastUsedAt": _time(row.last_used_at),
        "revokedAt": _time(row.revoked_at),
    }


def _item(request, row_or_owner, name=None):
    keeper = _store(request)
    owner_id = getattr(row_or_owner, "owner_id", row_or_owner)
    name = name or row_or_owner.name
    return keeper.item(secret_name(owner_id, name)) if hasattr(keeper, "item") else None


@router.get("")
def list_keys(request: Request, db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    rows = db.scalars(store.owned(AgentKey, owner.id).order_by(AgentKey.seq.desc())).all()
    return {"items": [key_view(row, _item(request, row)) for row in rows]}


@router.post("", status_code=201)
def make_key(body: KeyIn, request: Request, db: Db, owner: Owner):
    store.lock(db, owner.id)
    keeper = _store(request)
    if isinstance(keeper, secrets.NoStore):
        raise HTTPException(409, "No Keychain is set up for this app, so a key cannot be kept.")
    taken = store.owned(AgentKey, owner.id).where(func.lower(AgentKey.name) == body.name)
    if db.scalars(taken).first():
        raise HTTPException(409, "A key with this name exists, or existed. Choose another name.")
    key = "tj_" + random.token_urlsafe(32)
    row = AgentKey(owner_id=owner.id, name=body.name, prefix=key[:8], key_hash=key_hash(key))
    db.add(row)
    db.flush()
    try:
        keeper.put(secret_name(owner.id, body.name), key)
    except secrets.SecretError:
        db.rollback()
        raise HTTPException(409, "The key could not be saved in the Keychain.") from None
    try:
        db.refresh(row)
        answer = key_view(row, _item(request, row))
        db.commit()
    except Exception:
        keeper.delete(secret_name(owner.id, body.name))
        raise
    return answer


@router.post("/{key_id}/revoke")
def revoke_key(key_id: UUID, request: Request, db: Db, owner: Owner):
    store.lock(db, owner.id)
    row = fetch(db, AgentKey, owner.id, key_id)
    if row.revoked_at:
        raise HTTPException(409, "The key is already revoked.")
    row.revoked_at = func.clock_timestamp()
    db.flush()
    db.refresh(row)
    answer = key_view(row, _item(request, row))
    db.commit()
    # the hash is what counts; the stored copy is removed so it cannot be used by mistake
    _store(request).delete(secret_name(row.owner_id, row.name))
    return answer
