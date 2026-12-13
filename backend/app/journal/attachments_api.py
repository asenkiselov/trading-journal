"""Screenshots on a trade (TRD-P0-014). The image is sent as the whole request body."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select

from app.journal import store, views
from app.journal.deps import Db, Owner, fetch
from app.journal.models import Attachment, TradeRow
from app.storage import LocalStorage

router = APIRouter(prefix="/api")

MAX_BYTES = 10 * 1024 * 1024
MAX_PER_TRADE = 20
SUFFIXES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


def _kind(content):
    """Decided by the first bytes; names and headers can say anything."""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


async def _body(request: Request) -> bytes:
    """Stops reading as soon as there is too much, whatever length was announced."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_BYTES:
            raise HTTPException(413, "A screenshot can be at most 10 MB.")
    return bytes(content)


def _storage(request):
    return LocalStorage(request.app.state.settings.data_dir)


def _refuse_voided(db, owner_id, trade_id):
    if fetch(db, TradeRow, owner_id, trade_id).voided_at:
        raise HTTPException(409, "The trade is voided.")


@router.post("/trades/{trade_id}/attachments", status_code=201)
def add_attachment(
    trade_id: UUID,
    request: Request,
    db: Db,
    owner: Owner,
    content: Annotated[bytes, Depends(_body)],
):
    kind = _kind(content)
    if not kind:
        raise HTTPException(415, "Only PNG, JPEG and WebP images can be attached.")
    store.lock(db, owner.id)
    _refuse_voided(db, owner.id, trade_id)
    held = select(func.count()).where(
        Attachment.owner_id == owner.id, Attachment.trade_id == trade_id
    )
    if db.scalar(held) >= MAX_PER_TRADE:
        raise HTTPException(409, f"A trade can hold {MAX_PER_TRADE} screenshots.")
    storage = _storage(request)
    name, digest = storage.save(f"attachments/{owner.id}", content, SUFFIXES[kind])
    try:
        attachment = Attachment(
            owner_id=owner.id,
            trade_id=trade_id,
            name=name,
            content_type=kind,
            size=len(content),
            content_hash=digest,
        )
        db.add(attachment)
        db.flush()
        db.refresh(attachment)
        answer = views.attachment_view(attachment)
        db.commit()
    except Exception:
        storage.delete(name)
        raise
    return answer


@router.get("/attachments/{attachment_id}")
def read_attachment(attachment_id: UUID, request: Request, db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    attachment = fetch(db, Attachment, owner.id, attachment_id)
    try:
        content = _storage(request).read(attachment.name)
    except FileNotFoundError:
        raise HTTPException(404, "The file is missing.") from None
    return Response(content, media_type=attachment.content_type)


@router.delete("/attachments/{attachment_id}", status_code=204)
def delete_attachment(attachment_id: UUID, request: Request, db: Db, owner: Owner):
    store.lock(db, owner.id)
    attachment = fetch(db, Attachment, owner.id, attachment_id)
    _refuse_voided(db, owner.id, attachment.trade_id)
    db.delete(attachment)
    db.flush()
    # before the commit: if the file cannot go, the screenshot stays listed to try again
    _storage(request).delete(attachment.name)
    db.commit()
