"""One upload: checked whole, then saved whole or not at all (API-P0-006 to 008, 013).

Files come inside the JSON as base64, so an agent's tool can pass them as plain arguments
(D8bb-1). Each is judged by its first bytes, never by its name.
"""

import base64
import binascii
import hashlib
import json
import re
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from pydantic import AfterValidator, Field, StringConstraints, ValidationError
from sqlalchemy import func, select

from app.journal import store
from app.journal.models import TradeRow
from app.journal.schemas import Input, no_nul
from app.plans.models import Plan
from app.research import blocks as parts
from app.research.blocks import Blocks
from app.research.models import Analysis, AnalysisFile, AnalysisVersion
from app.rules.api import Ticker
from app.rules.bans import ticker_key
from app.storage import LocalStorage

MAX_REQUEST = 60 * 1024 * 1024
MAX_FILE = 20 * 1024 * 1024
MAX_FILES = 10
SUFFIXES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}

Key = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._:-]{1,80}$")]
Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(no_nul),
]
FileName = Title
Verdict = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=40), AfterValidator(no_nul)
]
Text = Annotated[str, Field(max_length=200_000), AfterValidator(no_nul)]


def _sensible_day(value):
    if not date(1990, 1, 1) <= value <= date(2100, 1, 1):
        raise ValueError("the date is out of range")
    return value


class FileIn(Input):
    name: FileName
    data: str = Field(max_length=MAX_REQUEST)


class AnalysisIn(Input):
    subject: Literal["ticker", "market"] = "ticker"
    symbol: Ticker | None = None
    type: Literal["setup", "news", "sentiment", "review", "other", "market"] | None = None
    period: Literal["daily", "weekly"] | None = None
    date: Annotated[date, AfterValidator(_sensible_day)]
    verdict: Verdict | None = None
    title: Title
    markdown: Text
    key: Key | None = None
    plan_id: UUID | None = None
    trade_id: UUID | None = None
    files: list[FileIn] = Field(default_factory=list, max_length=MAX_FILES)
    share_with_everyone: bool = False
    # the drawn parts of a market update (D8bc-1)
    blocks: Blocks | None = None


def _wrong(field, kind_of):
    return RequestValidationError([{"loc": ("body", field), "type": kind_of}])


def _check_shape(sent):
    """Errors that name the field, as for any other bad value."""
    if sent.subject == "market":
        for field in ("symbol", "plan_id", "trade_id"):
            if getattr(sent, field) is not None:
                raise _wrong(Input.model_config["alias_generator"](field), "not_for_market")
        if sent.period is None:
            raise _wrong("period", "missing")
        if sent.type not in (None, "market"):
            raise _wrong("type", "not_for_market")
        sent.type = "market"
    else:
        if not sent.symbol:
            raise _wrong("symbol", "missing")
        if sent.period is not None:
            raise _wrong("period", "only_for_market")
        if sent.type in (None, "market"):
            raise _wrong("type", "missing" if sent.type is None else "only_for_market")
        if sent.key and sent.key.startswith("market:"):
            raise _wrong("key", "kept_for_market")
        if sent.blocks is not None:
            raise _wrong("blocks", "only_for_market")
    return sent


def kind(content):
    """Decided by the first bytes; names and headers can say anything."""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    return None


async def body(request: Request) -> bytes:
    """Stops reading as soon as there is too much, whatever length was announced."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_REQUEST:
            raise HTTPException(413, "An upload can be at most 60 MB.")
    return bytes(content)


def parse(content):
    try:
        sent = AnalysisIn.model_validate_json(content)
    except ValidationError as error:
        # location and type only: the default repeats what was sent
        # read by hand, so "body" is put in front as FastAPI does for every other route
        problems = [{"loc": ("body", *e["loc"]), "type": e["type"]} for e in error.errors()]
        raise RequestValidationError(problems) from None
    return _check_shape(sent)


def _problem(index, kind_of):
    return RequestValidationError([{"loc": ("body", "files", index, "data"), "type": kind_of}])


def decode(files):
    """[(name, content, kind)] or a 422/413 naming the file; nothing is written yet."""
    found = []
    for index, sent in enumerate(files):
        data = re.sub(r"\s+", "", sent.data)
        # a data: address is how many tools write a file; the part after the comma is the file
        if data.startswith("data:") and ";base64," in data:
            data = data.split(";base64,", 1)[1]
        try:
            content = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raise _problem(index, "base64") from None
        if len(content) > MAX_FILE:
            raise HTTPException(413, f"File {index + 1} is over 20 MB.")
        content_kind = kind(content)
        if not content_kind:
            raise _problem(index, "file_kind")
        found.append((sent.name, content, content_kind))
    return found


def _hash(sent, files):
    # what the version says; links belong to the analysis, so a resend without them repeats
    fields = sent.model_dump(mode="json", exclude={"files", "key", "plan_id", "trade_id"})
    fields["files"] = [[name, hashlib.sha256(content).hexdigest()] for name, content, _ in files]
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def _check_link(db, owner_id, model, row_id, field, symbol):
    """The owner's own plan or trade, on the same ticker."""
    if row_id is None:
        return
    row = db.scalar(store.owned(model, owner_id).where(model.id == row_id))
    if not row:
        raise _wrong(field, "unknown")
    if ticker_key(row.symbol) != ticker_key(symbol):
        raise _wrong(field, "other_ticker")


def _latest(db, analysis_id):
    query = select(AnalysisVersion).where(AnalysisVersion.analysis_id == analysis_id)
    return db.scalar(query.order_by(AnalysisVersion.number.desc()).limit(1))


def _same_without_key(db, owner_id, digest):
    """An upload with no key that was already saved: the same content on a keyless analysis."""
    query = (
        select(Analysis)
        .join(AnalysisVersion, AnalysisVersion.analysis_id == Analysis.id)
        .where(Analysis.owner_id == owner_id, Analysis.key.is_(None))
        .where(AnalysisVersion.content_hash == digest)
    )
    for analysis in db.scalars(query):
        if _latest(db, analysis.id).content_hash == digest:
            return analysis
    return None


def _target(db, owner_id, sent, key):
    """The analysis this upload adds to, or None for a new one; 409 if the key is another's."""
    analysis = db.scalar(store.owned(Analysis, owner_id).where(Analysis.key == key))
    if analysis is None:
        return None
    same = (
        analysis.subject == sent.subject
        and analysis.type == sent.type
        and analysis.period == sent.period
        and analysis.ticker_key == (ticker_key(sent.symbol) if sent.symbol else None)
    )
    for field in ("plan_id", "trade_id"):
        held, wanted = getattr(analysis, field), getattr(sent, field)
        same = same and (held is None or wanted is None or held == wanted)
    if not same:
        raise HTTPException(
            409, "The key belongs to an analysis of another ticker, kind, plan or trade."
        )
    return analysis


def save(db, storage: LocalStorage, owner_id, author, sent):
    """(analysis, repeated). Files are written last and removed again if anything fails."""
    files = decode(sent.files)
    store.lock(db, owner_id)
    _check_link(db, owner_id, Plan, sent.plan_id, "planId", sent.symbol)
    _check_link(db, owner_id, TradeRow, sent.trade_id, "tradeId", sent.symbol)
    digest = _hash(sent, files)
    key = sent.key or (f"market:{sent.period}:{sent.date}" if sent.subject == "market" else None)
    if key:
        analysis = _target(db, owner_id, sent, key)
        if analysis and _latest(db, analysis.id).content_hash == digest:
            return analysis, True
    else:
        analysis = _same_without_key(db, owner_id, digest)
        if analysis:
            return analysis, True
    if analysis is None:
        analysis = Analysis(
            owner_id=owner_id,
            key=key,
            subject=sent.subject,
            symbol=sent.symbol,
            ticker_key=ticker_key(sent.symbol) if sent.symbol else None,
            type=sent.type,
            period=sent.period,
        )
        db.add(analysis)
    for field in ("plan_id", "trade_id"):
        if getattr(sent, field) is not None:
            setattr(analysis, field, getattr(sent, field))
    db.flush()
    held = select(func.count()).where(AnalysisVersion.analysis_id == analysis.id)
    version = AnalysisVersion(
        owner_id=owner_id,
        analysis_id=analysis.id,
        number=db.scalar(held) + 1,
        day=sent.date,
        verdict=sent.verdict or None,
        title=sent.title,
        markdown=sent.markdown,
        blocks=parts.stored(sent.blocks) if sent.blocks else None,
        author=author,
        content_hash=digest,
        share_proposed=sent.share_with_everyone,
    )
    db.add(version)
    db.flush()
    written = []
    try:
        for position, (name, content, content_kind) in enumerate(files):
            stored, file_hash = storage.save(
                f"research/{owner_id}", content, SUFFIXES[content_kind]
            )
            written.append(stored)
            db.add(
                AnalysisFile(
                    owner_id=owner_id,
                    version_id=version.id,
                    position=position,
                    name=name,
                    content_type=content_kind,
                    size=len(content),
                    content_hash=file_hash,
                    stored_name=stored,
                )
            )
        db.flush()
        db.commit()
    except BaseException:
        db.rollback()
        for stored in written:
            storage.delete(stored)
        raise
    return analysis, False
