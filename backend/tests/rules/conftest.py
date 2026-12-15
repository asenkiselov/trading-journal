from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.journal.store import lock
from app.models import now
from app.rules import breaks, evaluate
from app.rules.models import BreakRow, LimitSet
from tests.journal.conftest import ann, api, other_api  # noqa: F401 - shared fixtures
from tests.sync.conftest import connection, ingest  # noqa: F401

BLANK = {
    "riskPerTrade": None,
    "newTradesPerDay": None,
    "openPositions": None,
    "positionsPerSector": None,
    "totalOpenRisk": None,
    "stopDistance": None,
    "positionSize": None,
    "lossPerDay": None,
    "lossPerWeek": None,
    "lossPerMonth": None,
}


@pytest.fixture
def save(api):  # noqa: F811
    """Save both tiers as the screen does, on top of what is stored now."""

    def save(active="drawdown", drawdown=None, normal=None, status=201):
        current = api.get("/api/rules").json()["limits"]
        body = {
            "basedOn": current and current["id"],
            "active": active,
            "drawdown": BLANK | (drawdown or {}),
            "normal": BLANK | (normal or {}),
        }
        response = api.post("/api/rules/limits", json=body)
        assert response.status_code == status, response.text
        return response.json()

    return save


@pytest.fixture
def past_limits(db, ann):  # noqa: F811
    """Limits as if they had been saved on that day, long before the test runs."""

    def past_limits(saved_at=datetime(2024, 1, 2, tzinfo=UTC), **over):
        row = LimitSet(
            owner_id=ann.id,
            active="drawdown",
            drawdown=BLANK | over,
            normal=BLANK,
            saved_at=saved_at,
        )
        db.add(row)
        db.commit()

    return past_limits


@pytest.fixture
def check_again(db, ann):  # noqa: F811
    """What every change ends with, run by hand."""

    def check_again():
        db.expire_all()
        lock(db, ann.id)
        breaks.refresh(db, ann.id)
        db.commit()

    return check_again


@pytest.fixture
def stored(db):
    """The break records, by rule or all."""

    def stored(rule=None):
        db.expire_all()
        rows = db.scalars(select(BreakRow).order_by(BreakRow.seq)).all()
        return [r for r in rows if rule in (None, r.rule)]

    return stored


@pytest.fixture
def explain(db):
    """Write a reason as the API does."""

    def explain(row, reason="made-up reason"):
        row.reason, row.explained_at, row.explained_actual = reason, now(), row.actual_value
        db.commit()

    return explain


@pytest.fixture(autouse=True)
def before_plans(request, monkeypatch):
    """These tests are about the rules without plans: accounts keep the setup rule.

    The plan rule (D8a-1) is tested in test_plan_checks, tests/plans and `with_plans` tests.
    """
    if "with_plans" not in request.keywords:
        monkeypatch.setattr(evaluate, "WITHOUT_START", None)
