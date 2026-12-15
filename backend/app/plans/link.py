"""Which plan covers which trade (PLAN-P0-007, 012). Run with every check of the journal.

A trade gets the newest open plan for its ticker, direction and account that was saved
(and, for an agent's plan, accepted) before its first fill. The user can choose another
earlier plan or none. A link that a change of the fills makes invalid is undone.
"""

from sqlalchemy import func, select

from app.journal import store
from app.journal.models import TradeRow
from app.plans import state as states
from app.plans.models import Plan, PlanRefusal
from app.rules.bans import ticker_key


def fits(plan, mine):
    """Same account and direction, and the ticker under any name the trade has had."""
    trade = mine.trade
    return (plan.broker, plan.account, plan.direction) == (
        trade.broker,
        trade.account,
        trade.direction,
    ) and ticker_key(plan.symbol) in mine.keys


def _record(trade_row, plan):
    conflict = dict(trade_row.conflict or {})
    found = list(conflict.get("plan", []))
    if str(plan.id) not in found:
        found.append(str(plan.id))
    conflict["plan"] = found
    trade_row.conflict = conflict


def _unlink(plan):
    plan.trade_id, plan.link_kind, plan.linked_at = None, None, None


def _link(plan, trade_id, kind, at):
    plan.trade_id, plan.link_kind, plan.released = trade_id, kind, False
    plan.linked_at, plan.ever_linked = at, True


def _clock(db):
    return db.scalar(select(func.clock_timestamp()))


def relink(db, owner_id, facts, rows):
    """Bring every link up to date. `facts` and `rows` as `evaluate.load` gives them.

    Returns True if anything changed, so that the facts must be read again.
    """
    plans = db.scalars(store.owned(Plan, owner_id).order_by(Plan.seq)).all()
    if not plans:
        return False
    live = {mine.id: mine for mine in facts.trades}
    refused = set(
        db.scalars(store.owned(PlanRefusal, owner_id).with_only_columns(PlanRefusal.trade_id))
    )
    first = {mine.id: facts.opened(mine).at for mine in live.values()}
    changed = _settle_merges(db, plans, live, first, rows, refused)
    for plan in plans:
        if plan.trade_id is None:
            continue
        mine = live.get(plan.trade_id)
        if mine is None:
            # hidden while its fills do not count (kept for the user's entries): left alone
            trade_row = db.get(TradeRow, plan.trade_id)
            if trade_row is None or trade_row.voided_at is not None:
                plan.released = True  # a voided trade lets its plan go for good
                _unlink(plan)
                changed = True
            continue
        if not fits(plan, mine) or not states.counts_before(plan, first[mine.id]):
            if plan.link_kind == "user":
                _record(rows[mine.id], plan)
            _unlink(plan)
            changed = True
    if changed:
        db.flush()  # a trade's plan is let go before another one is given
    taken = {plan.trade_id for plan in plans if plan.trade_id}
    at = None
    # a plan let go by the user is not handed to another trade; the user can still choose it
    free = [plan for plan in plans if plan.trade_id is None and not plan.released]
    for mine in sorted(live.values(), key=lambda m: first[m.id]):
        if mine.id in taken or mine.id in refused:
            continue
        found = [p for p in free if fits(p, mine) and states.counts_before(p, first[mine.id])]
        if found:
            best = max(found, key=lambda p: (p.identified_at, p.seq))
            at = at or _clock(db)
            _link(best, mine.id, "auto", at)
            free.remove(best)
            changed = True
    if changed:
        db.flush()
    return changed


def _newest(plans):
    return max(plans, key=lambda p: (p.identified_at, p.seq))


def _settle_merges(db, plans, live, first, rows, refused):
    """For each trade that a rebuild joined others into: a valid plan the user chose, else
    "no plan" if the user chose that, else the newest valid plan. The rest are let go."""
    joined = {}
    for plan in plans:
        if plan.pending_trade_id is not None:
            joined.setdefault(plan.pending_trade_id, []).append(plan)
    for trade_id, held in joined.items():
        mine = live.get(trade_id)
        for plan in held:
            plan.pending_trade_id = None
        if mine is None:
            continue  # the joined trade is hidden: its plans are free, not let go
        valid = [p for p in held if fits(p, mine) and states.counts_before(p, first[trade_id])]
        chosen = [p for p in valid if p.link_kind == "user"]
        keep = None
        if chosen:
            keep = _newest(chosen)
            refusal = db.get(PlanRefusal, trade_id)
            if refusal is not None:
                db.delete(refusal)
                refused.discard(trade_id)
        elif trade_id not in refused and valid:
            keep = _newest(valid)
        for plan in held:
            if plan is keep:
                plan.trade_id = trade_id
            else:
                if plan.link_kind == "user":
                    _record(rows[trade_id], plan)
                plan.released = True
                _unlink(plan)
    if joined:
        db.flush()
    return bool(joined)


def eligible(plans, mine, first_at):
    """The plans the user may choose for a trade, newest first."""
    found = [
        p
        for p in plans
        if fits(p, mine) and p.trade_id in (None, mine.id) and states.counts_before(p, first_at)
    ]
    return sorted(found, key=lambda p: (p.identified_at, p.seq), reverse=True)


def choose(db, owner_id, trade_row, plan):
    """The user's choice: `plan`, or None for no plan."""
    query = store.owned(Plan, owner_id).where(Plan.trade_id == trade_row.id)
    for current in db.scalars(query):
        if plan is None or current.id != plan.id:
            current.released = True
            _unlink(current)
    refusal = db.get(PlanRefusal, trade_row.id)
    if plan is None and refusal is None:
        db.add(PlanRefusal(trade_id=trade_row.id, owner_id=owner_id))
    elif plan is not None and refusal is not None:
        db.delete(refusal)
    db.flush()
    if plan is not None:
        _link(plan, trade_row.id, "user", _clock(db))
    db.flush()


def merge_trades(db, owner_id, old_row, new_row):
    """A rebuild joins `old_row` into `new_row`. Their plans wait for the next `relink`,
    which knows the joined trade's first fill (D8a-7); a "no plan" choice comes along."""
    query = store.owned(Plan, owner_id).where(Plan.trade_id.in_([old_row.id, new_row.id]))
    for plan in db.scalars(query):
        plan.trade_id, plan.pending_trade_id = None, new_row.id
    db.flush()
    refusal = db.get(PlanRefusal, old_row.id)
    if refusal is not None:
        if old_row.direction == new_row.direction and db.get(PlanRefusal, new_row.id) is None:
            db.add(PlanRefusal(trade_id=new_row.id, owner_id=owner_id))
        db.delete(refusal)
    db.flush()


def forget_trade(db, owner_id, row):
    """A trade row that a rebuild removes: its plans are free again, not let go."""
    query = store.owned(Plan, owner_id).where(Plan.trade_id == row.id)
    for plan in db.scalars(query):
        _unlink(plan)
    db.flush()
