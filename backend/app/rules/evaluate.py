"""Gathers the facts of one owner's journal and runs every check on a trade (RUL-P0-019)."""

from dataclasses import replace

from app.journal import store, views
from app.journal.results import ZERO, assign_borrow_fees
from app.rules import entry, loss, size
from app.rules.facts import BREAK, CANNOT, NOT_CHECKED, OK, Facts, StopFact, TradeFacts, end_of
from app.rules.limits import LimitHistory, Saved, Tier
from app.rules.models import LimitSet, TickerBan, TickerSector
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
    """{fill id: earlier tickers}, from what the sync changed."""
    found = {}
    for change in db.scalars(store.owned(SyncChange, owner_id).order_by(SyncChange.created_at)):
        if change.kind == "changed" and "symbol" in (change.old or {}):
            found.setdefault(change.fill_id, []).append(change.old["symbol"])
    return found


def _facts_of(journal, row, borrow, former):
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
        stops={
            key: [
                StopFact(e.kind, e.price, e.effective_at, e.created_at, e.confirmed, e.estimated)
                for e in found
            ]
            for key, found in events.items()
        },
        disputed=frozenset(key for key, row_id in ids.items() if str(row_id) in disputed),
        has_setup=bool(row.setup_id and row.setup_confirmed),
        no_plan=row.no_plan,
    )


def load(db, owner_id):
    """(facts, every trade row by id). Each table is read once."""
    journal = views.Journal(db, owner_id)
    rows = {row.id: row for row in journal.rows()}
    values, borrow = {}, {}
    for value in db.scalars(store.owned(AccountValue, owner_id)):
        if value.currency == "USD":
            values.setdefault((value.broker, value.account), {})[value.day] = value.total
    for fee in journal.borrow_fees:
        borrow.setdefault((fee.broker, fee.account), []).append((fee.fee_date, fee.amount))
    saved = [
        Saved(s.saved_at, Tier.model_validate(getattr(s, s.active)))
        for s in db.scalars(store.owned(LimitSet, owner_id).order_by(LimitSet.seq))
    ]
    good = store.owned(SyncRun, owner_id).where(SyncRun.status == "ok")
    by_trade, former = _borrow_by_trade(journal), _former_names(db, owner_id)
    live = [row for row in rows.values() if row.voided_at is None]
    facts = Facts(
        trades=[_facts_of(journal, row, by_trade, former) for row in live],
        fills=journal.fills,
        values=values,
        borrow=borrow,
        sectors={s.symbol: s.sector for s in db.scalars(store.owned(TickerSector, owner_id))},
        limits=LimitHistory(saved),
        bans=list(db.scalars(store.owned(TickerBan, owner_id).order_by(TickerBan.seq))),
        synced_at=max((run.started_at for run in db.scalars(good)), default=None),
    )
    return facts, rows


def _worst(checks):
    """The gravest result; of equals the last, when the most shares were held."""
    return max(enumerate(checks), key=lambda pair: (SEVERITY.index(pair[1].status), pair[0]))[1]


def checks(facts, mine):
    """Every result for one trade, in the order of time."""

    def limits(moment):
        return facts.limits.in_force(moment.at)[0]

    found = []
    for number, tranche in enumerate(mine.trade.tranches):
        # against a stop, the order counts at its average price of the day
        fills, ends = facts.moments(tranche), facts.day_ends(tranche)
        for rule, when in ((size.risk, ends), (size.position_size, fills), (size.open_risk, ends)):
            worst = _worst([rule(facts, mine, m, limits(m)) for m in when])
            found.append(replace(worst, tranche=number))
        found.append(entry.no_stop(facts, mine, number))
        distance = _worst([entry.stop_distance(facts, mine, number, m, limits(m)) for m in ends])
        found.append(replace(distance, tranche=number))
        found.append(entry.banned(facts, mine, number))
        if number:
            found.append(entry.add_to_loser(facts, mine, number))

    opened = facts.opened(mine)
    for rule in (size.open_positions, size.sector, size.new_trades):
        found.append(rule(facts, mine, opened, limits(opened)))
    found += [loss.loss_limit(facts, mine, period, limits(opened)) for period in loss.RULES]
    found += [entry.re_entry(facts, mine), entry.no_plan(facts, mine), loss.pause(facts, mine)]

    for move in entry.stop_moves(facts, mine):
        found.append(move)
        moment = end_of(move.at)
        if facts.is_open(mine, moment):
            risk = size.open_risk(facts, mine, moment, limits(moment))
            found.append(replace(risk, tranche=move.tranche))

    marked = [replace(c, retrospective=facts.limits.in_force(c.at)[1]) for c in found]
    return sorted(marked, key=lambda c: c.at)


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
}


def view(check):
    return {
        "rule": check.rule,
        "status": check.status,
        "at": check.at.isoformat(),
        "unit": UNITS.get(check.rule, "percent"),
        "limit": _text(check.limit),
        "actual": _text(check.actual),
        "missing": list(check.missing),
        "tranche": check.tranche,
        "enteredLate": check.entered_late,
        "retrospective": check.retrospective,
    }


def _text(value):
    # not rounded to a few places, or a break could look like a figure at the limit
    return str(value) if isinstance(value, int) else views.number(value)
