"""Plans entered by hand (spec 5): saved, sized, previewed, changed before entry, cancelled.

The app sets every time the rules depend on (PLAN-P0-003). A plan once linked is frozen.
"""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field, StringConstraints
from sqlalchemy import func, select

from app.journal import store
from app.journal.deps import Actor, Db, Owner, fetch
from app.journal.models import Setup
from app.journal.schemas import Account, Broker, Input, Notes, Positive
from app.journal.views import money, number
from app.plans import actual
from app.plans import state as states
from app.plans.models import Plan, PlanVersion
from app.plans.preview import preview
from app.plans.sizing import WrongSide, size
from app.rules import evaluate
from app.rules.api import Ticker, _ban
from app.rules.breaks import refresh
from app.rules.facts import end_of, event_day

router = APIRouter(prefix="/api/plans")

Direction = Literal["long", "short"]
SetupText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class AcceptIn(Input):
    version: int = Field(ge=1)  # the number of the version shown to the user


class PlanIn(Input):
    broker: Broker | None = None
    account: Account | None = None
    symbol: Ticker
    direction: Direction
    setup_id: UUID | None = None
    # a setup an agent names that is not in the list: kept for the user to map (spec 5)
    setup_text: SetupText | None = None
    entry: Positive
    stop: Positive
    verdict: Literal["FAIL", "CONDITIONAL_PASS"]
    conditions: Notes = ""
    analysis_note: Notes = ""


def _account(facts, sent):
    if bool(sent.broker) != bool(sent.account):
        raise HTTPException(422, "Send the broker and the account together, or neither.")
    if sent.broker and sent.account:
        return sent.broker, sent.account
    known = sorted(set(facts.values) | {t.account for t in facts.trades})
    if len(known) == 1:
        return known[0]
    raise HTTPException(422, "Choose the account the plan is for.")


def _sized(facts, account, sent, at):
    limits = facts.limits.in_force(at)[0]
    value = facts.account_value(account, event_day(end_of(at)))
    try:
        sizing = size(
            value, limits.risk_per_trade, limits.position_size, sent.entry, sent.stop,
            sent.direction,
        )  # fmt: skip
    except WrongSide as problem:
        raise HTTPException(422, f"The stop is on the wrong side: {problem}.") from None
    return sizing, value, limits


def _check_setup(db, owner_id, setup_id):
    if setup_id is not None and not db.scalar(
        store.owned(Setup, owner_id).where(Setup.id == setup_id)
    ):
        raise HTTPException(422, "Unknown setup.")


def _version(db, owner, plan, sent, facts, at, author):
    _check_setup(db, owner.id, sent.setup_id)
    sizing, value, limits = _sized(facts, (plan.broker, plan.account), sent, at)
    row = PlanVersion(
        owner_id=owner.id,
        plan_id=plan.id,
        setup_id=sent.setup_id,
        setup_text=sent.setup_text or None,
        entry=sent.entry,
        stop=sent.stop,
        verdict=sent.verdict,
        conditions=sent.conditions,
        analysis_note=sent.analysis_note,
        account_value=value,
        risk_limit=limits.risk_per_trade,
        position_limit=limits.position_size,
        shares=sizing.shares,
        risk=sizing.risk,
        target_2r=sizing.target_2r,
        target_3r=sizing.target_3r,
        size_reason=sizing.reason,
        author=author,
    )
    db.add(row)
    return row


def _versions(db, owner_id, plan_ids):
    query = (
        store.owned(PlanVersion, owner_id)
        .where(PlanVersion.plan_id.in_(plan_ids))
        .order_by(PlanVersion.seq)
    )
    found = {}
    for row in db.scalars(query):
        found.setdefault(row.plan_id, []).append(row)
    return found


def version_view(row, number_):
    return {
        "number": number_,
        "setupId": row.setup_id and str(row.setup_id),
        "setupText": row.setup_text,
        "entry": number(row.entry),
        "stop": number(row.stop),
        "verdict": row.verdict,
        "conditions": row.conditions,
        "analysisNote": row.analysis_note,
        "accountValue": number(row.account_value),
        "riskLimit": number(row.risk_limit),
        "positionLimit": number(row.position_limit),
        "shares": row.shares,
        "risk": number(row.risk),
        "position": number(row.shares * row.entry) if row.shares is not None else None,
        "target2r": number(row.target_2r),
        "target3r": number(row.target_3r),
        "sizeReason": row.size_reason,
        "author": row.author,
        "createdAt": row.created_at.isoformat(),
    }


def plan_view(plan, versions, at):
    return {
        "id": str(plan.id),
        "broker": plan.broker,
        "account": plan.account,
        "symbol": plan.symbol,
        "direction": plan.direction,
        "identifiedAt": plan.identified_at.isoformat(),
        "readyAt": states.ready_at(plan).isoformat(),
        "expiresAt": states.expires_at(plan).isoformat(),
        "author": plan.author,
        "byAgent": plan.by_agent,
        "acceptedAt": plan.accepted_at and plan.accepted_at.isoformat(),
        "cancelledAt": plan.cancelled_at and plan.cancelled_at.isoformat(),
        "state": states.state(plan, at),
        "ready": states.is_ready(plan, at),
        "tradeId": plan.trade_id and str(plan.trade_id),
        "linkKind": plan.link_kind,
        "frozen": states.frozen(plan),
        "current": version_view(versions[-1], len(versions)),
    }


def _detail(db, owner_id, plan, facts=None):
    at = clock(db)
    versions = _versions(db, owner_id, [plan.id])[plan.id]
    facts = facts or evaluate.load(db, owner_id)[0]
    current = versions[-1]
    sizing = _Sizing(current)
    found, ban = preview(
        facts, (plan.broker, plan.account), plan.symbol, current.entry, current.stop, sizing, at
    )
    return plan_view(plan, versions, at) | {
        "againstActual": _against(facts, plan, versions),
        "versions": [version_view(v, n) for n, v in reversed(list(enumerate(versions, 1)))],
        "preview": found,
        "ban": ban and _ban(ban),
    }


def _against(facts, plan, versions):
    """PLAN-P1-001: a linked plan against its trade's first entry, as the trade shows it."""
    mine = next((m for m in facts.trades if plan.trade_id and m.id == plan.trade_id), None)
    if mine is None:
        return None
    used = states.version_before(versions, facts.opened(mine).at)
    return actual.for_trade(used, mine)


class _Sizing:
    """A stored version as the preview reads a size."""

    def __init__(self, version):
        self.shares, self.risk = version.shares, version.risk
        self.position = version.shares * version.entry if version.shares is not None else None


def clock(db):
    """Now, by the database's clock, which also stamps identification and acceptance."""
    return db.scalar(select(func.clock_timestamp()))


def _changeable(db, plan, cancelling=False):
    # a plan let go by its trade can still be cancelled, but never changed (PLAN-P0-008)
    if plan.trade_id is not None or (states.frozen(plan) and not cancelling):
        raise HTTPException(409, "The plan was linked to a trade, so it can no longer change.")
    current = states.state(plan, clock(db))
    if current in (states.CANCELLED, states.EXPIRED):
        raise HTTPException(409, f"The plan is {current}, so it can no longer change.")


def _saved(db, owner, plan, facts=None):
    """`facts`, if read before the change: a plan changes none that the preview uses."""
    db.flush()
    refresh(db, owner.id)
    answer = _detail(db, owner.id, plan, facts)
    db.commit()
    return answer


@router.get("")
def list_plans(
    db: Db,
    owner: Owner,
    state: Annotated[Literal[*states.STATES] | None, Query()] = None,
    symbol: Annotated[str | None, Query(max_length=40)] = None,
    ready: bool = False,
):
    store.lock(db, owner.id, shared=True)
    query = store.owned(Plan, owner.id).order_by(Plan.seq.desc())
    if symbol:
        query = query.where(Plan.symbol == symbol.strip().upper())
    plans = db.scalars(query).all()
    versions = _versions(db, owner.id, [p.id for p in plans])
    at = clock(db)
    if ready:
        # the ready list: oldest ready first (D10da-6)
        plans = sorted(plans, key=lambda p: (states.ready_at(p), p.seq))
    views = [plan_view(p, versions[p.id], at) for p in plans if p.id in versions]
    return [v for v in views if state in (None, v["state"]) and (not ready or v["ready"])]


@router.post("/size")
def size_plan(sent: PlanIn, db: Db, owner: Owner):
    """The size and the preview of a plan that is not saved."""
    store.lock(db, owner.id, shared=True)
    facts, _ = evaluate.load(db, owner.id)
    at, account = clock(db), _account(facts, sent)
    sizing, _, _ = _sized(facts, account, sent, at)
    found, ban = preview(facts, account, sent.symbol, sent.entry, sent.stop, sizing, at)
    return {
        "broker": account[0],
        "account": account[1],
        "shares": sizing.shares,
        "risk": number(sizing.risk),
        "position": number(sizing.position),
        "target2r": number(sizing.target_2r),
        "target3r": number(sizing.target_3r),
        "sizeReason": sizing.reason,
        "riskMoney": money(sizing.risk),
        "preview": found,
        "ban": ban and _ban(ban),
    }


@router.post("", status_code=201)
def add_plan(sent: PlanIn, db: Db, owner: Owner, author: Actor):
    store.lock(db, owner.id)
    facts, _ = evaluate.load(db, owner.id)
    broker, account = _account(facts, sent)
    plan = Plan(
        owner_id=owner.id,
        broker=broker,
        account=account,
        symbol=sent.symbol,
        direction=sent.direction,
        author=author,
    )
    db.add(plan)
    db.flush()
    db.refresh(plan)
    _version(db, owner, plan, sent, facts, clock(db), author)
    return _saved(db, owner, plan, facts)


@router.get("/{plan_id}")
def read_plan(plan_id: UUID, db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    return _detail(db, owner.id, fetch(db, Plan, owner.id, plan_id))


@router.put("/{plan_id}")
def change_plan(plan_id: UUID, sent: PlanIn, db: Db, owner: Owner, author: Actor):
    store.lock(db, owner.id)
    plan = fetch(db, Plan, owner.id, plan_id)
    if author.startswith("agent:"):
        latest = _versions(db, owner.id, [plan.id]).get(plan.id, [])
        # once the user accepted or wrote a version, the plan is theirs to change
        theirs = plan.accepted_at or any(v.author != author for v in latest)
        if not plan.by_agent or theirs:
            raise HTTPException(
                403, "Agents can change only agent plans the user has not taken up."
            )
    _changeable(db, plan)
    if bool(sent.broker) != bool(sent.account):
        raise HTTPException(422, "Send the broker and the account together, or neither.")
    same = (sent.symbol, sent.direction) == (plan.symbol, plan.direction)
    if not same or (sent.account and (sent.broker, sent.account) != (plan.broker, plan.account)):
        raise HTTPException(422, "The ticker, direction and account of a plan cannot change.")
    facts, _ = evaluate.load(db, owner.id)
    _version(db, owner, plan, sent, facts, clock(db), author)
    return _saved(db, owner, plan, facts)


@router.post("/{plan_id}/cancel")
def cancel_plan(plan_id: UUID, db: Db, owner: Owner):
    store.lock(db, owner.id)
    plan = fetch(db, Plan, owner.id, plan_id)
    _changeable(db, plan, cancelling=True)
    # the database's clock, as for the identification time it is compared with
    plan.cancelled_at = func.clock_timestamp()
    db.flush()
    db.refresh(plan)
    return _saved(db, owner, plan)


@router.post("/{plan_id}/accept")
def accept_plan(plan_id: UUID, sent: AcceptIn, db: Db, owner: Owner):
    """An agent's plan counts only once the user accepts it (D-031): the version they saw."""
    store.lock(db, owner.id)
    plan = fetch(db, Plan, owner.id, plan_id)
    if states.state(plan, clock(db)) != states.AWAITING:
        raise HTTPException(
            409, "Only an open agent plan that is not yet accepted can be accepted."
        )
    if len(_versions(db, owner.id, [plan.id]).get(plan.id, [])) != sent.version:
        raise HTTPException(409, "The plan changed since you looked at it. Read it again.")
    plan.accepted_at = func.clock_timestamp()
    db.flush()
    db.refresh(plan)
    return _saved(db, owner, plan)
