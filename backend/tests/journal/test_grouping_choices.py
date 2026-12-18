"""Phase 10da Task 1: grouping choices are stored per fill and every view reads them
(TRD-P1-001; D10da-1). Made-up fills."""

import pytest
from alembic import command
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.journal.models import FillRecord, GroupingChoice
from app.journal.rebuild import rebuild
from tests.journal.helpers import add, detail, trades


def two_orders(api):
    add(api, "buy", 10, 50, day=4, orderRef="o1")
    add(api, "buy", 5, 52, day=5, orderRef="o2")
    return trades(api)[0]["id"]


def choose(db, owner_id, fill_ids, key="group:made-up"):
    for fill_id in fill_ids:
        db.add(GroupingChoice(owner_id=owner_id, fill_id=fill_id, group_key=key, author="user"))
    db.flush()
    rebuild(db, owner_id, "test", "A1", "AAA")
    db.commit()


def fill_ids(db, owner_id):
    query = select(FillRecord.id).where(FillRecord.owner_id == owner_id)
    return list(db.scalars(query.order_by(FillRecord.executed_at)))


def test_every_view_reads_the_choice(api, db, ann):
    trade = two_orders(api)
    assert len(detail(api, trade)["tranches"]) == 2
    choose(db, ann.id, fill_ids(db, ann.id))
    (item,) = trades(api)
    shown = detail(api, item["id"])
    assert len(shown["tranches"]) == 1 and shown["tranches"][0]["quantity"] == "15"
    # the statistics and the account read the same grouping
    stats = api.get("/api/statistics").json()
    assert stats["trades"]["counts"]["open"] == 1


def test_one_choice_per_fill(api, db, ann):
    two_orders(api)
    first = fill_ids(db, ann.id)[0]
    db.add(GroupingChoice(owner_id=ann.id, fill_id=first, group_key="a", author="user"))
    db.flush()
    db.add(GroupingChoice(owner_id=ann.id, fill_id=first, group_key="b", author="user"))
    with pytest.raises(IntegrityError, match="uq_grouping_choices_fill"):
        db.flush()


def test_voiding_a_fill_drops_its_choice(api, db, ann):
    two_orders(api)
    ids = fill_ids(db, ann.id)
    choose(db, ann.id, ids)
    response = api.post(f"/api/fills/{ids[1]}/void", json={"reason": "made-up mistake"})
    assert response.status_code == 200, response.text
    kept = db.scalars(select(GroupingChoice.fill_id).where(GroupingChoice.owner_id == ann.id))
    assert list(kept) == [ids[0]]


def test_0016_down_and_up(engine, alembic_config):
    command.downgrade(alembic_config, "0015")
    assert "grouping_choices" not in inspect(engine).get_table_names()
    command.upgrade(alembic_config, "head")
    assert "grouping_choices" in inspect(engine).get_table_names()


def test_a_merge_follows_a_typed_fill_to_its_synced_copy(api, db, ann):
    """Voiding a typed fill the broker also reported: the broker's copy keeps the merge."""
    from datetime import UTC, datetime
    from decimal import Decimal

    add(api, "buy", 10, 50, day=4, orderRef="o1", commission="1")
    add(api, "buy", 5, 52, day=5, orderRef="o2")
    trade = trades(api)[0]["id"]
    ids = [t["id"] for t in detail(api, trade)["tranches"]]
    response = api.post(f"/api/trades/{trade}/merge", json={"trancheIds": ids})
    assert response.status_code == 200, response.text
    typed = fill_ids(db, ann.id)[0]
    db.add(FillRecord(owner_id=ann.id, broker="test", account="A1", symbol="AAA",
                      instrument_type="STK", side="buy", quantity=Decimal(10),
                      price=Decimal(50), commission=Decimal(1),
                      executed_at=datetime(2024, 3, 4, 15, tzinfo=UTC),
                      execution_ref="made-up-e1", order_ref="o1", source="synced"))  # fmt: skip
    db.flush()
    rebuild(db, ann.id, "test", "A1", "AAA")
    db.commit()
    response = api.post(f"/api/fills/{typed}/void", json={"reason": "the broker has it"})
    assert response.status_code == 200, response.text
    (item,) = trades(api)
    (tranche,) = detail(api, item["id"])["tranches"]
    assert tranche["quantity"] == "15"
