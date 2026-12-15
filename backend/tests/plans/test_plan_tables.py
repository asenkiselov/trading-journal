"""PLAN-P0-001 to 003, 008: the plan tables. All figures are made up."""

from datetime import UTC, datetime
from decimal import Decimal as D

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.journal import models as journal_models  # noqa: F401 - registers the tables
from app.plans.models import Plan, PlanStart, PlanVersion
from app.users import create_user


def test_users_that_already_exist_keep_the_old_plan_rule_until_now(engine, alembic_config):
    command.downgrade(alembic_config, "0010")
    before = datetime.now(UTC)
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into users (id, username, password_hash) "
                "values (gen_random_uuid(), 'old', 'x')"
            )
        )
    command.upgrade(alembic_config, "head")
    with engine.connect() as connection:
        since = connection.scalar(text("select since from plan_starts"))
    assert since >= before


def test_the_database_sets_the_identification_time(db):
    owner = create_user(db, "ann", "made-up-password-1")
    plan = Plan(
        owner_id=owner.id, broker="ibkr", account="U1", symbol="AAA", direction="long", author="ann"
    )
    db.add(plan)
    db.flush()
    db.add(
        PlanVersion(
            owner_id=owner.id,
            plan_id=plan.id,
            entry=D("10"),
            stop=D("9"),
            verdict="CONDITIONAL_PASS",
            author="ann",
        )
    )
    db.commit()
    db.refresh(plan)
    assert plan.identified_at is not None
    assert plan.trade_id is None and not plan.ever_linked
    assert db.query(PlanStart).count() == 0


def test_a_verdict_is_fail_or_conditional_pass(db):
    owner = create_user(db, "ann", "made-up-password-1")
    plan = Plan(
        owner_id=owner.id, broker="ibkr", account="U1", symbol="AAA", direction="long", author="ann"
    )
    db.add(plan)
    db.flush()
    db.add(
        PlanVersion(
            owner_id=owner.id,
            plan_id=plan.id,
            entry=D("10"),
            stop=D("9"),
            verdict="PASS",
            author="ann",
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
