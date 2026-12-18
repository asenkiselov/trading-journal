"""The agent activity log (API-P1-003, D10dc-3): every write an agent key sends, allowed or
refused, with when, which key, the route's pattern, the answer's status and the record it made.

Never the filled-in path, the query, the body or the key. Written once the answer is ready and
before it is sent, in its own transaction; a failure to log never changes the answer and is logged
by its kind only.
"""

import json
import logging
import uuid
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

from app.agents.models import AgentAction, AgentKey
from app.models import now

log = logging.getLogger(__name__)
KEPT = timedelta(days=400)
READS = {"GET", "HEAD", "OPTIONS"}
# an answer this long names no single record
LARGEST = 1_000_000


def _record_of(content):
    """The id of the record the answer names: a record id only, never other text."""
    try:
        named = json.loads(content).get("id")
        return str(uuid.UUID(named))
    except (ValueError, TypeError, AttributeError):
        return None


def _key_of(engine, sent):
    """(owner, key id, name) for a key the app knows, revoked ones too; else None."""
    # imported here: keys_api imports the app's deps
    from app.agents.keys_api import key_hash

    with DbSession(engine) as db:
        row = db.execute(
            select(AgentKey.owner_id, AgentKey.id, AgentKey.name).where(
                AgentKey.key_hash == key_hash(sent)
            )
        ).first()
    return tuple(row) if row else None


async def _acting(request):
    """Who sent it: set by the key check, or looked up here when the answer came before it
    (a wrong method, a body that could not be read, a key from a web page, a revoked key)."""
    acting = getattr(request.state, "acting_key", None)
    if acting is not None:
        return acting
    scheme, _, sent = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not sent.strip().startswith("tj_"):
        return None
    return await run_in_threadpool(_key_of, request.app.state.engine, sent.strip())


async def _safely(request):
    """Who sent it, or None, never an error: logging must not change the answer."""
    try:
        return await _acting(request)
    except Exception as error:
        log.warning("An agent action was not logged (%s).", type(error).__name__)
        return None


def _write(engine, acting, method, route, status, record_id):
    owner_id, key_id, key_name = acting
    with DbSession(engine) as db:
        db.add(
            AgentAction(
                owner_id=owner_id,
                key_id=key_id,
                key_name=key_name,
                method=method,
                route=route,
                status=status,
                record_id=record_id,
            )
        )
        db.execute(
            delete(AgentAction).where(
                AgentAction.owner_id == owner_id, AgentAction.at < now() - KEPT
            )
        )
        db.commit()


async def _log(request, acting, status, record_id=None):
    if acting is None:
        return
    try:
        route = getattr(request.scope.get("route"), "path", None) or "(no such route)"
        await run_in_threadpool(
            _write, request.app.state.engine, acting, request.method[:16], route[:200], status,
            record_id,
        )  # fmt: skip
    except Exception as error:  # the answer stands whatever happens here
        log.warning("An agent action was not logged (%s).", type(error).__name__)


async def failed(request):
    """Log a write that ended in an error the app did not answer (500)."""
    if request.method not in READS:
        await _log(request, await _safely(request), 500)


async def record(request, response):
    """Log an agent's write; returns the same answer."""
    if request.method in READS:
        return response
    acting = await _safely(request)  # once per request
    if acting is None:
        return response
    record_id = None
    kind = response.headers.get("content-type", "")
    size = response.headers.get("content-length")
    if (
        200 <= response.status_code < 300
        and kind.startswith("application/json")
        and size is not None
        and int(size) <= LARGEST
        and hasattr(response, "body_iterator")
    ):
        content = b"".join([chunk async for chunk in response.body_iterator])
        rebuilt = Response(content, status_code=response.status_code)
        # every header as sent, repeated ones too
        rebuilt.raw_headers = response.raw_headers
        response = rebuilt
        try:
            record_id = _record_of(content)
        except Exception as error:
            log.warning("An agent action's record was not read (%s).", type(error).__name__)
    await _log(request, acting, response.status_code, record_id)
    return response
