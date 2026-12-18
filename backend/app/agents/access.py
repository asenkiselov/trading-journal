"""The key check (API-P0-001 to 003). Kept apart from sign-in, so a server can wrap it later
(API-P2-001). A key is read only from the Authorization header and is never logged."""

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.agents import permissions
from app.agents.keys_api import key_hash
from app.agents.models import AgentKey
from app.models import User, now

REFUSED = "A valid agent key is needed."


def sent_key(request):
    """True when the request carries a key; then only the key decides."""
    return "authorization" in request.headers


def key_in_address(request):
    return any(
        name.lower() in ("key", "api_key", "token") or value.startswith("tj_")
        for name, value in request.query_params.multi_items()
    )


def agent_from(request):
    """Return (user, key row) for a valid key, or raise."""
    scheme, _, key = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not key.startswith("tj_"):
        raise HTTPException(401, REFUSED)
    if request.headers.get("origin") is not None:
        # a web page can send a header too; agents are programs, not pages (API-P0-003)
        raise HTTPException(403, "Agent keys cannot be used from a web page.")
    with DbSession(request.app.state.engine, expire_on_commit=False) as db:
        row = db.execute(
            select(AgentKey, User)
            .join(User, User.id == AgentKey.owner_id)
            .where(AgentKey.key_hash == key_hash(key.strip()))
        ).first()
        if not row or row[0].revoked_at is not None:
            raise HTTPException(401, REFUSED)
        agent, user = row
        # known before the check, so a refused write is logged too (API-P1-003)
        request.state.acting_key = (agent.owner_id, agent.id, agent.name)
        permissions.check(request.method, request.scope["route"].path)
        current = now()
        if not agent.last_used_at or current - agent.last_used_at > timedelta(minutes=1):
            agent.last_used_at = current
            db.commit()
        return user, agent
