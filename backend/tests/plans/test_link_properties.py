"""Spec 5 properties 1, 3 and 4 over any series of fills, plans and choices. Made-up data."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import delete, select

from app.journal.models import FillRecord, StopEvent, TradeRow, TrancheRow
from app.journal.rebuild import rebuild
from app.journal.store import lock
from app.models import now
from app.plans import link
from app.plans import state as states
from app.plans.models import Plan, PlanRefusal, PlanVersion
from app.rules import breaks, evaluate
from app.rules.models import BreakCheck, BreakRow

START = datetime(2024, 3, 11, 15, tzinfo=UTC)  # a Monday

steps = st.lists(
    st.one_of(
        st.tuples(
            st.just("fill"),
            st.sampled_from(["buy", "sell"]),
            st.integers(0, 20),
            st.sampled_from(["o1", "o2", None]),
        ),
        st.tuples(st.just("move"), st.integers(0, 9), st.integers(0, 20)),
        st.tuples(st.just("cancel"), st.integers(0, 9)),
        st.tuples(st.just("restore"), st.integers(0, 9)),
        st.tuples(
            st.just("plan"),
            st.integers(-3, 18),
            st.sampled_from([None, -1, 1, 30]),  # agent: accepted that many days after
        ),
        st.tuples(st.just("drop"), st.integers(0, 9)),
        st.tuples(st.just("choose"), st.integers(0, 9), st.integers(-1, 9)),
    ),
    min_size=2,
    max_size=10,
)


def _clear(db, owner):
    db.rollback()
    for model in (PlanRefusal, PlanVersion, Plan, BreakRow, StopEvent, TrancheRow, TradeRow,
                  FillRecord):  # fmt: skip
        db.execute(delete(model).where(model.owner_id == owner))
    db.commit()


def _check(db, owner, frozen_versions):
    facts, rows = evaluate.load(db, owner)
    live = {mine.id: mine for mine in facts.trades}
    plans = db.scalars(select(Plan).where(Plan.owner_id == owner)).all()
    covered = [p.trade_id for p in plans if p.trade_id]
    assert len(covered) == len(set(covered))  # property 3
    refused = set(db.scalars(select(PlanRefusal.trade_id)))
    for plan in plans:
        if plan.trade_id is None:
            continue
        mine = live[plan.trade_id]
        first = facts.opened(mine).at
        # property 1, and acceptance before the first fill for an agent's plan
        assert plan.identified_at < first
        assert states.counts_before(plan, first)
        assert link.fits(plan, mine)
        assert plan.ever_linked
    for mine in live.values():
        if mine.id in covered or mine.id in refused:
            continue
        free = [p for p in plans if p.trade_id is None and not p.released]
        assert not link.eligible(free, mine, facts.opened(mine).at), "a plan was owed"
    for version in db.scalars(select(PlanVersion).where(PlanVersion.owner_id == owner)):
        seen = (version.entry, version.stop, version.verdict, version.created_at)
        assert frozen_versions.setdefault(version.id, seen) == seen  # property 4


@settings(
    max_examples=50, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(steps=steps)
def test_links_stay_valid(db, ann, steps):
    owner, key = ann.id, ("test", "A1", "AAA")
    _clear(db, owner)
    fills, plans, frozen_versions = [], [], {}
    for number, (what, *how) in enumerate(steps):
        if what == "fill":
            side, day, order = how
            record = FillRecord(
                owner_id=owner, broker="test", account="A1", symbol="AAA", instrument_type="STK",
                side=side, quantity=Decimal(1), price=Decimal(10), commission=Decimal(0),
                executed_at=START + timedelta(days=day), execution_ref=f"e{number}",
                order_ref=order, source="synced",
            )  # fmt: skip
            db.add(record)
            fills.append(record)
        elif what == "plan":
            day, accepted = how
            at = START + timedelta(days=day, hours=-1)
            plan = Plan(
                owner_id=owner, broker="test", account="A1", symbol="AAA", direction="long",
                author="ann" if accepted is None else "agent:desk", identified_at=at,
                accepted_at=None if accepted is None else at + timedelta(days=accepted),
            )  # fmt: skip
            db.add(plan)
            db.flush()
            db.add(
                PlanVersion(
                    owner_id=owner, plan_id=plan.id, entry=Decimal(10), stop=Decimal(9),
                    verdict="CONDITIONAL_PASS", author="ann", created_at=at,
                )
            )  # fmt: skip
            plans.append(plan)
        elif what == "drop" and plans:
            plan = plans[how[0] % len(plans)]
            if not states.frozen(plan):
                plan.cancelled_at = now()
        elif what == "choose":
            facts, rows = evaluate.load(db, owner)
            if facts.trades:
                mine = facts.trades[how[0] % len(facts.trades)]
                every = db.scalars(select(Plan).where(Plan.owner_id == owner)).all()
                choices = link.eligible(every, mine, facts.opened(mine).at)
                wanted = None if how[1] < 0 or not choices else choices[how[1] % len(choices)]
                link.choose(db, owner, rows[mine.id], wanted)
        elif fills:
            record = fills[how[0] % len(fills)]
            if what == "move":
                record.executed_at = START + timedelta(days=how[1])
            else:
                record.cancelled_at = now() if what == "cancel" else None
        db.flush()
        rebuild(db, owner, *key)
        lock(db, owner)
        breaks.refresh(db, owner)
        db.commit()
        assert db.get(BreakCheck, owner).failed_at is None
        _check(db, owner, frozen_versions)


class Journal:
    """Fills and plans written as a sync would, then rebuilt and checked."""

    def __init__(self, db, owner):
        self.db, self.owner, self.number = db, owner, 0
        _clear(db, owner)

    def fill(self, side, day):
        self.number += 1
        record = FillRecord(
            owner_id=self.owner, broker="test", account="A1", symbol="AAA", instrument_type="STK",
            side=side, quantity=Decimal(1), price=Decimal(10), commission=Decimal(0),
            executed_at=START + timedelta(days=day), execution_ref=f"e{self.number}",
            source="synced",
        )  # fmt: skip
        self.db.add(record)
        self.settle()
        return record

    def plan(self, day):
        at = START + timedelta(days=day)
        plan = Plan(
            owner_id=self.owner, broker="test", account="A1", symbol="AAA", direction="long",
            author="ann", identified_at=at,
        )  # fmt: skip
        self.db.add(plan)
        self.db.flush()
        self.db.add(
            PlanVersion(
                owner_id=self.owner, plan_id=plan.id, entry=Decimal(10), stop=Decimal(9),
                verdict="CONDITIONAL_PASS", author="ann", created_at=at,
            )
        )  # fmt: skip
        self.settle()
        return plan

    def settle(self):
        self.db.flush()
        rebuild(self.db, self.owner, "test", "A1", "AAA")
        lock(self.db, self.owner)
        breaks.refresh(self.db, self.owner)
        self.db.commit()
        assert self.db.get(BreakCheck, self.owner).failed_at is None

    def trade_of(self, record):
        self.db.expire_all()
        facts, rows = evaluate.load(self.db, self.owner)
        return next(m for m in facts.trades if record.id in m.trade.fill_ids), rows

    def choose(self, record, plan):
        mine, rows = self.trade_of(record)
        link.choose(self.db, self.owner, rows[mine.id], plan)
        self.settle()
        return mine.id


def test_a_users_plan_stays_while_the_trade_is_hidden(db, ann):
    journal = Journal(db, ann.id)
    older, newer = journal.plan(0), journal.plan(1)
    entry = journal.fill("buy", 2)
    trade_id = journal.choose(entry, older)
    assert newer.trade_id is None
    entry.cancelled_at = now()  # the broker withdraws the execution for a while
    journal.settle()
    entry.cancelled_at = None
    journal.settle()
    db.expire_all()
    assert (older.trade_id, older.link_kind, older.released) == (trade_id, "user", False)


def test_a_refusal_stays_when_the_users_plan_no_longer_fits_the_joined_trade(db, ann):
    journal = Journal(db, ann.id)
    journal.plan(0)  # would be owed to the joined trade, but for the refusal
    first = journal.fill("buy", 1)
    sell = journal.fill("sell", 2)
    chosen = journal.plan(3)
    later = journal.fill("buy", 4)
    journal.choose(first, None)
    journal.choose(later, chosen)
    sell.executed_at = START + timedelta(days=5)  # one trade from day 1
    journal.settle()
    mine, rows = journal.trade_of(first)
    db.expire_all()
    assert db.scalars(select(Plan).where(Plan.trade_id == mine.id)).all() == []
    assert db.get(PlanRefusal, mine.id) is not None
    assert chosen.released
    assert str(chosen.id) in rows[mine.id].conflict["plan"]


def test_the_users_valid_plan_wins_in_a_join(db, ann):
    journal = Journal(db, ann.id)
    mine_plan = journal.plan(0)
    first = journal.fill("buy", 1)
    sell = journal.fill("sell", 2)
    newer = journal.plan(1.5)
    journal.fill("buy", 3)  # gets `newer` by itself
    journal.choose(first, mine_plan)
    sell.executed_at = START + timedelta(days=5)
    journal.settle()
    mine, _ = journal.trade_of(first)
    db.expire_all()
    assert (mine_plan.trade_id, mine_plan.link_kind) == (mine.id, "user")
    assert newer.trade_id is None and newer.released
