"""Break records: found once, explained by the user, cleared only by the data (RUL-P0-017, 018)."""

import logging
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.journal import store
from app.models import User, now
from app.rules import evaluate
from app.rules.facts import BREAK, CANNOT
from app.rules.models import BreakCheck, BreakRow

log = logging.getLogger(__name__)


def refresh(db, owner_id):
    """Check the whole journal and bring the breaks up to date. Every change ends with this.

    The caller holds the owner lock and commits. A failure here never undoes the caller's
    change: the breaks stay as they were, and the Breaks screen says they may be out of date.
    """
    db.flush()  # a problem with the caller's own change is the caller's
    state = _state(db, owner_id)
    try:
        with db.begin_nested():
            unknown = _compare(db, owner_id)
    except Exception as error:
        # the text of the error could repeat figures, so only its kind is kept
        log.warning("Checking the rules failed (%s).", type(error).__name__)
        state.failed_at, state.error = now(), type(error).__name__[:100]
    else:
        state.checked_at, state.failed_at, state.error = now(), None, None
        state.unknown = unknown
    db.flush()


def refresh_one(db, owner_id):
    """On its own, after something that is already saved. Never raises."""
    try:
        store.lock(db, owner_id)
        refresh(db, owner_id)
        db.commit()
    except Exception as error:
        db.rollback()
        log.warning("The rule check could not be saved (%s).", type(error).__name__)
        _note_failure(db, owner_id, error)


def _note_failure(db, owner_id, error):
    """Once more, only to let the screen say that the breaks may be out of date."""
    try:
        store.lock(db, owner_id)
        state = _state(db, owner_id)
        state.failed_at, state.error = now(), type(error).__name__[:100]
        db.commit()
    except Exception as second:
        db.rollback()
        log.warning("That could not be recorded either (%s).", type(second).__name__)


def _state(db, owner_id):
    state = db.get(BreakCheck, owner_id)
    if state is None:
        state = BreakCheck(owner_id=owner_id, unknown=[])
        db.add(state)
        db.flush()
    return state


def refresh_everyone(engine):
    """At the start: for trades from before this version, or when the checks have changed."""
    with Session(engine) as db:
        owners = db.scalars(select(User.id)).all()
        db.commit()
        for owner_id in owners:
            refresh_one(db, owner_id)


def _compare(db, owner_id):
    """Link plans, then add, update, reopen and clear breaks.

    Returns the trades that could not be fully judged.
    """
    # imported here: the plans package builds on the rules
    from app.plans import link

    facts, rows = evaluate.load(db, owner_id)
    if link.relink(db, owner_id, facts, rows):
        facts, _ = evaluate.load(db, owner_id)
    results = evaluate.check_all(facts)
    symbols = {mine.id: mine.trade.symbol for mine in facts.trades}
    found = {(i, c.rule, c.cause): c for i, checks in results.items() for c in checks}

    current, cleared = {}, {}
    rows = db.scalars(store.owned(BreakRow, owner_id).order_by(BreakRow.seq)).all()
    for row in rows:
        key = (row.trade_id, row.rule, row.cause)
        if row.cleared_at is None:
            current[key] = row
        elif key not in cleared or cleared[key].cleared_at <= row.cleared_at:
            cleared[key] = row

    for key, check in found.items():
        if check.status != BREAK:
            continue
        row = current.pop(key, None) or cleared.get(key)
        if row is None:
            row = BreakRow(owner_id=owner_id, rule=check.rule, cause=check.cause, found_at=now())
            row.trade_id = key[0]
            db.add(row)
        row.cleared_at = None
        row.symbol, row.tranche = symbols[key[0]], check.tranche
        row.limit_value, row.actual_value = _figure(check.limit), _figure(check.actual)
        row.happened_at, row.retrospective = check.at, check.retrospective

    for key, row in current.items():
        if key in found and found[key].status == CANNOT:
            continue  # what is not known is not a pass
        if row.retrospective and not row.reason:
            db.delete(row)  # judged by limits of a later day; nothing was recorded at the time
        else:
            row.cleared_at = now()
    db.flush()
    return _unknown(results, symbols)


def _figure(value):
    """As the API shows it, so that both always agree."""
    text = evaluate.figure(value)
    return None if text is None else Decimal(text)


def _unknown(results, symbols):
    listed = []
    for trade_id, checks in results.items():
        rules = {c.rule for c in checks if c.status == CANNOT and not c.retrospective}
        if rules:
            listed.append(
                {"tradeId": str(trade_id), "symbol": symbols[trade_id], "rules": sorted(rules)}
            )
    return listed
