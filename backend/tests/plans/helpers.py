"""Plans as the screen sends them. All tickers and figures are made up."""

from datetime import UTC, datetime, timedelta

import pytest

from app.sync.models import AccountValue
from app.sync.run import today

PLAN = {
    "broker": "test",
    "account": "A1",
    "symbol": "aaa",
    "direction": "long",
    "setupId": None,
    "entry": "50",
    "stop": "48",
    "verdict": "CONDITIONAL_PASS",
    "conditions": "made-up condition",
    "analysisNote": "made-up note",
}


def new_plan(api, status=201, **over):
    response = api.post("/api/plans", json=PLAN | over)
    assert response.status_code == status, response.text
    return response.json()


def value_of(db, owner, total="10000", account="A1", broker="test", day=None):
    db.add(
        AccountValue(
            owner_id=owner.id, broker=broker, account=account, currency="USD", total=total,
            cash=total, stock=0, day=day or today() - timedelta(days=1),
            reported_at=datetime.now(UTC),
        )
    )  # fmt: skip
    db.commit()


@pytest.fixture
def value(db, ann):
    value_of(db, ann)
