"""A trade's plan: which one covers it, which others could, and what it suggests (spec 5)."""

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.journal import store
from app.journal.deps import Db, Owner, fetch
from app.journal.models import StopEvent, TradeRow
from app.journal.schemas import Input
from app.journal.trades_api import _check_side, settle_stops
from app.plans import actual, link
from app.plans import state as states
from app.plans.api import _versions, clock, plan_view, version_view
from app.plans.models import Plan
from app.rules import evaluate
from app.rules.breaks import refresh

router = APIRouter(prefix="/api/trades")


class PlanChoice(Input):
    plan_id: UUID | None


def _loaded(db, owner_id, trade_id):
    facts, rows = evaluate.load(db, owner_id)
    row = fetch(db, TradeRow, owner_id, trade_id)
    mine = next((m for m in facts.trades if m.id == row.id), None)
    return facts, row, mine


def _view(db, owner_id, facts, row, mine):
    plans = db.scalars(store.owned(Plan, owner_id).order_by(Plan.seq)).all()
    if mine is None:  # voided
        return {"plan": None, "suggested": {"setupId": None, "stop": None}, "choices": []}
    first = facts.opened(mine).at
    current = next((p for p in plans if p.trade_id == row.id), None)
    choices = link.eligible(plans, mine, first)
    versions = _versions(db, owner_id, [p.id for p in {*choices, *([current] if current else [])}])
    at = clock(db)
    plan, suggested = None, {"setupId": None, "stop": None}
    if current:
        found = versions[current.id]
        used = states.version_before(found, first)
        number = found.index(used) + 1
        plan = plan_view(current, found, at) | {
            "version": version_view(used, number),
            # PLAN-P1-001: the version that covered the trade, against its first entry
            "againstActual": actual.for_trade(used, mine),
        }
        if used.setup_id and not (row.setup_id and row.setup_confirmed):
            suggested["setupId"] = str(used.setup_id)
        first_tranche = mine.trade.tranches[0]
        if not [s for s in mine.stops[first_tranche.key] if s.kind != "move"]:
            suggested["stop"] = plan["version"]["stop"]
    return {
        "plan": plan,
        "suggested": suggested,
        "choices": [plan_view(p, versions[p.id], at) for p in choices if p.id in versions],
    }


@router.get("/{trade_id}/plan")
def read_trade_plan(trade_id: UUID, db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    facts, row, mine = _loaded(db, owner.id, trade_id)
    return _view(db, owner.id, facts, row, mine)


@router.put("/{trade_id}/plan")
def choose_plan(trade_id: UUID, sent: PlanChoice, db: Db, owner: Owner):
    """Another earlier plan, or none (PLAN-P0-007)."""
    store.lock(db, owner.id)
    facts, row, mine = _loaded(db, owner.id, trade_id)
    if mine is None:
        raise HTTPException(409, "The trade is voided.")
    plan = None
    if sent.plan_id is not None:
        plan = fetch(db, Plan, owner.id, sent.plan_id)
        plans = db.scalars(store.owned(Plan, owner.id)).all()
        if plan not in link.eligible(plans, mine, facts.opened(mine).at):
            raise HTTPException(
                409,
                "Only an open plan for this ticker, direction and account, saved (and accepted)"
                " before the first fill and not covering another trade, can be chosen.",
            )
    link.choose(db, owner.id, row, plan)
    refresh(db, owner.id)
    facts, row, mine = _loaded(db, owner.id, trade_id)
    answer = _view(db, owner.id, facts, row, mine)
    db.commit()
    return answer


@router.post("/{trade_id}/plan/confirm-stop")
def confirm_planned_stop(trade_id: UUID, db: Db, owner: Owner):
    """The plan's stop becomes the first entry's original stop, entered by the user."""
    store.lock(db, owner.id)
    facts, row, mine = _loaded(db, owner.id, trade_id)
    if mine is None:
        raise HTTPException(409, "The trade is voided.")
    view = _view(db, owner.id, facts, row, mine)
    price = view["suggested"]["stop"]
    if price is None:
        raise HTTPException(409, "There is no planned stop to confirm.")
    first_tranche = mine.trade.tranches[0]
    tranche_id = mine.rows.get(first_tranche.key)
    if tranche_id is None:
        raise HTTPException(409, "The entry is not stored yet. Try again.")
    used = view["plan"]["version"]
    # the fill can be worse than planned: a stop past the entry is no stop
    _check_side(mine.trade, first_tranche, Decimal(used["stop"]))
    db.add(
        StopEvent(
            owner_id=owner.id,
            tranche_id=tranche_id,
            kind="original",
            price=Decimal(used["stop"]),
            effective_at=facts.opened(mine).at,
            author=owner.username,
            reason="the plan's stop",
        )
    )
    settle_stops(db, owner.id, row, tranche_id)
    db.flush()
    refresh(db, owner.id)
    facts, row, mine = _loaded(db, owner.id, trade_id)
    answer = _view(db, owner.id, facts, row, mine)
    db.commit()
    return answer
