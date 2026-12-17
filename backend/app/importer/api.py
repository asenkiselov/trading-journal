"""Upload the trade log, decide about its rows, apply, and read the report."""

import hashlib
import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, StringConstraints

from app.importer import check, keys, readiness, report, workbook
from app.importer.apply import apply
from app.importer.models import ImportAcceptance, ImportRow, ImportSetup
from app.importer.plan import Plan, restored, stored
from app.journal import store
from app.journal.deps import Db, Owner, fetch
from app.journal.models import Setup
from app.journal.schemas import Input, Notes
from app.journal.views import number
from app.models import now
from app.rules.breaks import refresh
from app.sync.run import today

router = APIRouter(prefix="/api/import")


class Mapping(Input):
    text: Annotated[Notes, StringConstraints(max_length=200)]
    setup_id: UUID | None = None
    no_plan: bool = False


class Decision(Input):
    decision: Literal["link", "skip", "clear"]
    entries: Annotated[list[str], Field(max_length=50)] = []
    note: Annotated[Notes, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class Accept(Input):
    note: Annotated[Notes, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class Confirm(Input):
    token: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


def _view(plan, warnings=()):
    if not plan.records:
        return {"uploaded": False}
    rows = []
    for record in plan.records:
        row, found = restored(record.data), plan.found[record.key]
        rows.append(
            {
                "id": str(record.id),
                "number": row.number,
                "ticker": row.ticker,
                "direction": row.direction,
                "shares": number(row.shares),
                "entryDate": row.entry_date and row.entry_date.isoformat(),
                "entryPrice": number(row.entry_price),
                "stop": number(row.stop),
                "estimated": row.estimated,
                "setup": row.setup,
                "note": row.note,
                "status": found.status,
                "how": found.how,
                "entries": found.entries,
                "suggestions": found.suggestions,
                "problem": row.problem,
                "skipNote": record.skip_note if found.status == "skipped" else None,
            }
        )
    counted = {}
    for row in plan.rows.values():
        if not row.problem:
            counted[row.setup] = counted.get(row.setup, 0) + 1
    texts = [
        {
            "text": text,
            "rows": counted[text],
            "setupId": setup and str(setup),
            "noPlan": no_plan,
            "mapped": bool(setup or no_plan),
        }
        for text, (setup, no_plan) in plan.mapping.items()
    ]
    preview = []
    for action in plan.trades:
        trade_row, trade, _ = plan.evaluated[action["tradeId"]]
        preview.append(
            {
                "tradeId": str(action["tradeId"]),
                "symbol": trade_row.symbol,
                "entryDate": next(
                    e.day.isoformat()
                    for e, row_, *_ in plan.entries.values()
                    if row_.id == trade_row.id
                ),
                "rows": action["rowNumbers"],
                "stopPrices": [number(s["price"]) for s in action["stops"]],
                "setupName": plan.setup_names.get(action["setupId"]),
                "noteText": action["notes"],
                "stops": len(action["stops"]),
                "estimatedStops": sum(s["estimated"] for s in action["stops"]),
                "setup": bool(action["setupId"]),
                "noPlan": action["noPlan"],
                "notes": action["notes"] is not None,
                "kept": sorted(set(action["kept"])),
                "problems": action["problems"],
            }
        )
    return {
        "uploaded": True,
        "warnings": list(warnings),
        "rows": rows,
        "entries": {
            ref: {
                "tradeId": e.trade,
                "account": ref.split("|")[0],
                "symbol": e.symbol,
                "direction": e.direction,
                "date": e.day.isoformat(),
                "quantity": number(e.quantity),
                "price": number(e.price, 4),
            }
            for ref, (e, *_) in plan.entries.items()
            if any(e.symbol == r.ticker for r in plan.rows.values())
        },
        "setupTexts": texts,
        "preview": {
            "trades": preview,
            "changes": plan.changes(),
            "token": plan.token(),
        },
        "report": report.build(plan),
    }


@router.get("")
def read_import(db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    plan = Plan(db, owner.id)
    return _view(plan) | _acceptance(db, owner.id, plan)


async def _body(request: Request) -> bytes:
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > workbook.MAX_BYTES:
            raise HTTPException(413, "The file can be at most 5 MB.")
    return bytes(content)


@router.post("/workbook")
def upload(db: Db, owner: Owner, content: Annotated[bytes, Depends(_body)]):
    try:
        rows = workbook.parse(content)
    except workbook.WorkbookError as problem:
        raise HTTPException(422, str(problem)) from None
    if not rows:
        raise HTTPException(422, "The sheet has no trade rows.")
    store.lock(db, owner.id)
    held = db.scalars(store.owned(ImportRow, owner.id)).all()
    found, warnings = keys.assign(held, [(row, stored(row)) for row in rows])
    for record in held:
        record.present = False
    for row, record, key in found:
        if not record:
            record = ImportRow(owner_id=owner.id, key=key)
            db.add(record)
        record.number, record.data, record.present = row.number, stored(row), True
    db.flush()
    answer = _view(Plan(db, owner.id), warnings)
    db.commit()
    return answer


@router.put("/setup-map")
def set_mapping(body: Mapping, db: Db, owner: Owner):
    store.lock(db, owner.id)
    if body.setup_id:
        if body.no_plan:
            raise HTTPException(422, "Choose a setup or no plan, not both.")
        if fetch(db, Setup, owner.id, body.setup_id).retired_at:
            raise HTTPException(409, "That setup is retired.")
    query = store.owned(ImportSetup, owner.id).where(ImportSetup.text == body.text)
    entry = db.scalar(query)
    if not entry:
        entry = ImportSetup(owner_id=owner.id, text=body.text)
        db.add(entry)
    entry.setup_id, entry.no_plan = body.setup_id, body.no_plan
    db.flush()
    answer = _view(Plan(db, owner.id))
    db.commit()
    return answer


@router.put("/rows/{row_id}")
def decide(row_id: UUID, body: Decision, db: Db, owner: Owner):
    store.lock(db, owner.id)
    record = fetch(db, ImportRow, owner.id, row_id)
    if not record.present:
        raise HTTPException(409, "That row is not in the file you uploaded last.")
    record.decision = record.links = record.skip_note = None
    if body.decision == "skip":
        if not body.note:
            raise HTTPException(422, "Say why the row is skipped.")
        record.decision, record.skip_note = "skip", body.note
    elif body.decision == "link":
        db.flush()
        plan = Plan(db, owner.id)
        links = sorted(set(body.entries))
        if not links or not set(links) <= set(plan.entries):
            raise HTTPException(422, "Choose an entry from the list.")
        if len({plan.entries[x][1].id for x in links}) > 1:
            raise HTTPException(422, "One row can belong to one trade only.")
        if plan.rows[record.key].problem:
            raise HTTPException(409, "The row cannot be read, so it cannot be linked.")
        record.decision, record.links = "link", links
    db.flush()
    answer = _view(Plan(db, owner.id))
    db.commit()
    return answer


@router.post("/apply")
def apply_import(body: Confirm, db: Db, owner: Owner):
    store.lock(db, owner.id)
    plan = Plan(db, owner.id)
    if plan.unmapped():
        raise HTTPException(409, "Choose what every setup text means first.")
    if body.token != plan.token():
        if plan.changes():
            raise HTTPException(409, "Something changed since the preview. Look again, then apply.")
        # nothing left to do, as when Apply is pressed twice
        return _view(plan)
    apply(db, owner.id, plan)
    refresh(db, owner.id)
    answer = _view(Plan(db, owner.id))
    db.commit()
    return answer


def _checked(plan):
    """The month-by-month check of the uploaded rows against the app's closed trades."""
    *gathered, left = check.gather(plan, report.build(plan)["trades"])
    return {"uploaded": True, **check.compare(*gathered), "leftOut": left}


@router.get("/check")
def read_check(db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    plan = Plan(db, owner.id)
    checked = _checked(plan) if plan.records else {"uploaded": False}
    answer = checked | _acceptance(db, owner.id, plan, checked if plan.records else None)
    found = readiness.build(db, owner.id, now(), today(), checked, answer["acceptance"])
    return answer | {"readiness": found}


def _fingerprint(plan, checked):
    """Which file and which figures: a corrected row, or a change in the app, is a new check."""
    rows = [record.data for record in plan.records]
    seen = {"rows": rows, "months": checked["months"], "overall": checked["overall"]}
    seen["leftOut"] = checked["leftOut"]
    text = json.dumps(seen, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def _accepted(record, fingerprint):
    return {
        "id": str(record.id),
        "acceptedAt": record.accepted_at.isoformat(),
        "workbookNet": record.workbook_net,
        "appNet": record.app_net,
        "counts": record.counts,
        "openDifferences": record.open_differences,
        "note": record.note,
        "current": record.fingerprint == fingerprint,
    }


def _acceptance(db, owner_id, plan, checked=None):
    query = store.owned(ImportAcceptance, owner_id).order_by(ImportAcceptance.seq.desc())
    latest = db.scalars(query.limit(1)).first()
    if not latest:
        return {"acceptance": None}
    if not plan.records:
        return {"acceptance": _accepted(latest, None)}
    return {"acceptance": _accepted(latest, _fingerprint(plan, checked or _checked(plan)))}


@router.post("/accept", status_code=201)
def accept(body: Accept, db: Db, owner: Owner):
    """Records that the differences are understood; allowed with some open (D10a-3)."""
    store.lock(db, owner.id)
    plan = Plan(db, owner.id)
    if not plan.records:
        raise HTTPException(409, "Upload the workbook first.")
    checked = _checked(plan)
    overall, fingerprint = checked["overall"], _fingerprint(plan, checked)
    record = ImportAcceptance(
        owner_id=owner.id,
        fingerprint=fingerprint,
        workbook_net=overall["workbook"]["net"],
        app_net=overall["app"]["net"],
        counts={"workbook": overall["workbook"], "app": overall["app"]},
        open_differences=sum(len(overall[kind]) for kind in check.DIFFERENCES),
        note=body.note,
    )
    db.add(record)
    db.flush()
    db.refresh(record)
    answer = _accepted(record, fingerprint)
    db.commit()
    return answer
