"""GET /api/agent-activity?keyName=&page=: what agents sent, newest first, 50 a page.

API-P1-003, D10dc-3.
"""

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.agents.activity import KEPT
from app.agents.models import AgentAction
from app.journal import store
from app.journal.deps import Db, Owner
from app.models import now

router = APIRouter(prefix="/api/agent-activity", tags=["agents"])
PAGE = 50


@router.get("")
def read_activity(
    db: Db,
    owner: Owner,
    key_name: Annotated[str | None, Query(alias="keyName", max_length=32)] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
):
    store.lock(db, owner.id, shared=True)
    # older ones are removed on the next write; never shown meanwhile
    query = store.owned(AgentAction, owner.id).where(AgentAction.at >= now() - KEPT)
    if key_name:
        query = query.where(AgentAction.key_name == key_name)
    query = query.order_by(AgentAction.at.desc(), AgentAction.seq.desc())
    found = list(db.scalars(query.offset((page - 1) * PAGE).limit(PAGE + 1)))
    names = db.scalars(
        select(AgentAction.key_name)
        .where(AgentAction.owner_id == owner.id, AgentAction.at >= now() - KEPT)
        .distinct()
        .order_by(AgentAction.key_name)
    )
    return {
        "items": [
            {
                "at": a.at.isoformat(),
                "key": a.key_name,
                "method": a.method,
                "route": a.route,
                "status": a.status,
                "recordId": a.record_id,
            }
            for a in found[:PAGE]
        ],
        "next": page + 1 if len(found) > PAGE else None,
        "keys": list(names),
    }
