"""Gathers the facts of one owner's journal and runs every check on a trade (RUL-P0-019)."""

from dataclasses import replace
from datetime import UTC, datetime, time, timedelta

from app.journal import store, views
from app.journal.grouping import EASTERN
from app.journal.results import ZERO, assign_borrow_fees
from app.rules import entry, loss, size
from app.rules.bans import ticker_key
from app.rules.facts import (
    BREAK,
    CANNOT,
    NOT_CHECKED,
    OK,
    Facts,
    PlanFact,
    Rename,
    StopFact,
    TradeFacts,
    end_of,
)
from app.rules.limits import LimitHistory, Saved, Tier
from app.rules.models import LimitSet, MergedStop, TickerBan, TickerSector
from app.sync.models import AccountValue, SyncChange, SyncRun

# an order can fill in parts; the worst moment of it is what counts
SEVERITY = [NOT_CHECKED, OK, CANNOT, BREAK]


def _borrow_by_trade(journal):
    """{trade index: [(day, its part of that day's fee)]}"""
    found = {}
    for fee in journal.borrow_fees:
        for (index, _), amount in assign_borrow_fees(journal.trades, [fee])[0].items():
            found.setdefault(index, []).append((fee.fee_date, amount))
    return found


def _former_names(db, owner_id):
    """({fill id: earlier tickers}, {(old, new): fills renamed}), from what the sync changed."""
    found, renamed = {}, {}
    for change in db.scalars(store.owned(SyncChange, owner_id).order_by(SyncChange.created_at)):
        if change.kind == "changed" and "symbol" in (change.old or {}):
            old, new = change.old["symbol"], change.new["symbol"]
            found.setdefault(change.fill_id, []).append(old)
            renamed.setdefault((ticker_key(old), ticker_key(new)), []).append(change.fill_id)
    return found, renamed


def _stop_fact(event, merged):
    origin = merged.get(event.id)
    return StopFact(
        kind=event.kind,
        price=event.price,
        effective_at=event.effective_at,
        entered_at=event.created_at,
        confirmed=event.confirmed,
        estimated=event.estimated,
        id=event.id,
        history=origin and origin.from_tranche,
        merged_into=origin and origin.into_tranche,
        merged_at=origin and origin.merged_at,
    )


def _facts_of(journal, row, borrow, former, merged):
    trade, result, events, ids = journal.evaluate(row)
    disputed = {found["tranche"] for found in (row.conflict or {}).get("stops", [])}
    charged = borrow.get(journal.grouped(row)[1], [])
    names = {name for i in trade.fill_ids for name in former.get(i, [])} - {trade.symbol}
    return TradeFacts(
        id=row.id,
        trade=trade,
        before_borrow=result.net + sum((amount for _, amount in charged), ZERO),
        borrow=charged,
        former=tuple(sorted(names)),
        stops={key: [_stop_fact(e, merged) for e in found] for key, found in events.items()},
        disputed=frozenset(key for key, row_id in ids.items() if str(row_id) in disputed),
        has_setup=bool(row.setup_id and row.setup_confirmed),
        no_plan=row.no_plan,
        rows=ids,
    )


def _synced(run):
    """Up to when a good run shows every fill. A loaded file covers any period, so it counts
    only up to the end of its last day, US Eastern (SYNC-P1-001)."""
    if run.source != "file" or run.period_to is None:
        return run.started_at
    covered = datetime.combine(run.period_to + timedelta(days=1), time(), EASTERN)
    return min(run.started_at, covered)


def load(db, owner_id):
    """(facts, every trade row by id). Each table is read once."""
    journal = views.Journal(db, owner_id)
    rows = {row.id: row for row in journal.rows()}
    values, borrow = {}, {}
    for value in db.scalars(store.owned(AccountValue, owner_id)):
        # an account in another currency is known, but its value cannot be used
        days = values.setdefault((value.broker, value.account), {})
        if value.currency == "USD":
            days[value.day] = value.total
    for fee in journal.borrow_fees:
        borrow.setdefault((fee.broker, fee.account), []).append((fee.fee_date, fee.amount))
    saved = [
        Saved(s.saved_at, Tier.model_validate(getattr(s, s.active)))
        for s in db.scalars(store.owned(LimitSet, owner_id).order_by(LimitSet.seq))
    ]
    # a loaded file counts only up to the end of its last day (_synced)
    good = store.owned(SyncRun, owner_id).where(SyncRun.status == "ok")
    by_trade = _borrow_by_trade(journal)
    former, renamed = _former_names(db, owner_id)
    merged = {m.stop_id: m for m in db.scalars(store.owned(MergedStop, owner_id))}
    live = [row for row in rows.values() if row.voided_at is None]
    facts = Facts(
        trades=[_facts_of(journal, row, by_trade, former, merged) for row in live],
        fills=journal.fills,
        values=values,
        borrow=borrow,
        sectors={s.symbol: s.sector for s in db.scalars(store.owned(TickerSector, owner_id))},
        limits=LimitHistory(saved),
        bans=list(db.scalars(store.owned(TickerBan, owner_id).order_by(TickerBan.seq))),
        synced_at=max((_synced(run) for run in db.scalars(good)), default=None),
    )
    _plans(db, owner_id, facts)
    facts.renames = [
        Rename(old, new, max(facts.moment(i) for i in fill_ids))
        for (old, new), fill_ids in renamed.items()
    ]
    return facts, rows


# an account made after plans came in needs them from its first trade (D8a-1)
WITHOUT_START = datetime.min.replace(tzinfo=UTC)


def _plans(db, owner_id, facts):
    """Each trade's linked plan, as it was at the first fill, and when plans start to count."""
    # imported here: the plans package builds on the rules
    from app.plans.models import Plan, PlanStart, PlanVersion
    from app.plans.state import version_before

    start = db.get(PlanStart, owner_id)
    facts.plans_since = start.since if start else WITHOUT_START
    linked = {
        p.trade_id: p
        for p in db.scalars(store.owned(Plan, owner_id).where(Plan.trade_id.isnot(None)))
    }
    if not linked:
        return
    query = (
        store.owned(PlanVersion, owner_id)
        .where(PlanVersion.plan_id.in_([p.id for p in linked.values()]))
        .order_by(PlanVersion.seq)
    )
    versions = {}
    for row in db.scalars(query):
        versions.setdefault(row.plan_id, []).append(row)
    for mine in facts.trades:
        plan = linked.get(mine.id)
        if plan is not None and plan.id in versions:
            used = version_before(versions[plan.id], facts.opened(mine).at)
            mine.plan = PlanFact(verdict=used.verdict, identified_at=plan.identified_at)


def _worst(checks):
    """The gravest result; of equals the last, when the most shares were held."""
    return max(enumerate(checks), key=lambda pair: (SEVERITY.index(pair[1].status), pair[0]))[1]


def checks(facts, mine):
    """Every result for one trade, in the order of time."""

    def limits(moment):
        return facts.limits.in_force(moment.at)[0]

    found = []
    for number, tranche in enumerate(mine.trade.tranches):
        about = []
        # against a stop, the order counts at its average price of the day
        fills, ends = facts.moments(tranche), facts.day_ends(tranche)
        for rule, when in ((size.risk, ends), (size.position_size, fills), (size.open_risk, ends)):
            worst = _worst([rule(facts, mine, m, limits(m)) for m in when])
            about.append(replace(worst, tranche=number))
        about.append(entry.no_stop(facts, mine, number))
        distance = _worst([entry.stop_distance(facts, mine, number, m, limits(m)) for m in ends])
        about.append(replace(distance, tranche=number))
        about.append(entry.banned(facts, mine, number))
        if number:
            about.append(entry.add_to_loser(facts, mine, number))
        found += [replace(check, cause=mine.cause(tranche)) for check in about]

    opened = facts.opened(mine)
    for rule in (size.open_positions, size.sector, size.new_trades):
        found.append(rule(facts, mine, opened, limits(opened)))
    found += [loss.loss_limit(facts, mine, period, limits(opened)) for period in loss.RULES]
    found += [entry.re_entry(facts, mine), entry.no_plan(facts, mine), loss.pause(facts, mine)]
    found += [entry.plan_fail(facts, mine), entry.plan_too_soon(facts, mine)]

    for move in entry.stop_moves(facts, mine):
        found.append(move)
        moment = end_of(move.at)
        # a stop moved with the profit only lowers the risk, so it cannot be what broke the limit
        if move.status != OK and facts.is_open(mine, moment):
            risk = size.open_risk(facts, mine, moment, limits(moment))
            found.append(replace(risk, tranche=move.tranche, cause=move.cause))

    marked = [replace(c, retrospective=facts.limits.in_force(c.at)[1]) for c in found]
    return sorted(marked, key=lambda c: c.at)


def check_all(facts):
    """{trade id: its results} for every trade, as one change can alter the results of others."""
    return {mine.id: checks(facts, mine) for mine in facts.trades}


def is_retrospective(facts, mine):
    return facts.limits.in_force(facts.opened(mine).at)[1]


UNITS = {
    "openPositions": "count",
    "positionsPerSector": "count",
    "newTradesPerDay": "count",
    "stopMoved": "price",
    "addToLoser": "price",
    "reEntry": "days",
    "pauseAfterLosses": "hours",
    "noStop": None,
    "bannedTicker": None,
    "noPlan": None,
    "planFail": None,
    "planTooSoon": "hours",
}


def view(check):
    return {
        "rule": check.rule,
        "status": check.status,
        "at": check.at.isoformat(),
        "unit": UNITS.get(check.rule, "percent"),
        "limit": figure(check.limit),
        "actual": figure(check.actual),
        "missing": list(check.missing),
        "tranche": check.tranche,
        "enteredLate": check.entered_late,
        "retrospective": check.retrospective,
    }


def figure(value):
    # not rounded to a few places, or a break could look like a figure at the limit
    return str(value) if isinstance(value, int) else views.number(value)
