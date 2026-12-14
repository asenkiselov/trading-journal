"""Breaks and the reasons for them (RUL-P0-017). Nothing here removes or dismisses a break."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.journal import store
from app.journal.deps import Db, Owner, fetch
from app.journal.schemas import Input, Reason
from app.journal.views import number
from app.models import now
from app.rules.evaluate import UNITS
from app.rules.models import BreakCheck, BreakRow

router = APIRouter(prefix="/api/breaks")
STATES = ("unexplained", "explained", "cleared", "retrospective")


class NewReason(Input):
    reason: Reason


def state_of(row):
    if row.cleared_at:
        return "cleared"
    if row.reason:
        return "explained"
    return "retrospective" if row.retrospective else "unexplained"


def _instant(value):
    return value and value.isoformat()


def _view(row):
    return {
        "id": str(row.id),
        "tradeId": row.trade_id and str(row.trade_id),
        "symbol": row.symbol,
        "rule": row.rule,
        "unit": UNITS.get(row.rule, "percent"),
        "limit": number(row.limit_value),
        "actual": number(row.actual_value),
        "tranche": row.tranche,
        "at": _instant(row.happened_at),
        "state": state_of(row),
        "reason": row.reason,
        "explainedAt": _instant(row.explained_at),
        "explainedActual": number(row.explained_actual),
        "foundAt": _instant(row.found_at),
        "clearedAt": _instant(row.cleared_at),
    }


@router.get("")
def list_breaks(
    db: Db,
    owner: Owner,
    status: Literal["unexplained", "explained", "cleared", "retrospective"] | None = None,
    trade_id: Annotated[UUID | None, Query(alias="tradeId")] = None,
):
    """`counts` are of all states, whatever `status` asks for."""
    store.lock(db, owner.id, shared=True)
    query = store.owned(BreakRow, owner.id)
    if trade_id:
        query = query.where(BreakRow.trade_id == trade_id)
    query = query.order_by(BreakRow.happened_at.desc(), BreakRow.seq.desc())
    items = [_view(row) for row in db.scalars(query)]
    counts = dict.fromkeys(STATES, 0)
    for item in items:
        counts[item["state"]] += 1
    check = db.get(BreakCheck, owner.id)
    return {
        "items": [i for i in items if status in (None, i["state"])],
        "counts": counts,
        "checkedAt": check and _instant(check.checked_at),
        "failedAt": check and _instant(check.failed_at),
        "unknown": check.unknown if check else [],
    }


@router.put("/{break_id}/reason")
def write_reason(break_id: UUID, body: NewReason, db: Db, owner: Owner):
    store.lock(db, owner.id)
    row = fetch(db, BreakRow, owner.id, break_id)
    state = state_of(row)
    if state == "cleared":
        raise HTTPException(409, "This break was cleared by a correction. It needs no reason.")
    if state == "retrospective":
        raise HTTPException(409, "This break is from before your first limits. It needs no reason.")
    row.reason, row.explained_actual = body.reason, row.actual_value
    row.explained_at = row.explained_at or now()
    db.flush()
    answer = _view(row)
    db.commit()
    return answer
