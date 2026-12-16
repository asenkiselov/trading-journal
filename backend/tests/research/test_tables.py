"""Task 1: analyses, versions, files and shares; only new tables (migration 0013)."""

import uuid

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.backup import archive
from app.research.models import Analysis, AnalysisVersion

TABLES = {"analyses", "analysis_versions", "analysis_files", "analysis_shares"}


def test_the_tables_exist(engine):
    assert TABLES <= set(inspect(engine).get_table_names())


def _analysis(owner_id, **values):
    return (
        Analysis(owner_id=owner_id, subject="ticker", symbol="AAA", ticker_key="AAA", type="setup")
        if not values
        else Analysis(owner_id=owner_id, **values)
    )


@pytest.mark.parametrize(
    "values",
    [
        {"subject": "ticker", "type": "setup"},  # no ticker
        {"subject": "ticker", "symbol": "AAA", "type": "market"},
        {"subject": "ticker", "symbol": "AAA", "type": "setup", "period": "daily"},
        {"subject": "market", "type": "market"},  # no period
        {"subject": "market", "type": "market", "period": "hourly"},
        {"subject": "market", "symbol": "AAA", "type": "market", "period": "daily"},
        {"subject": "market", "type": "news", "period": "daily"},
        {"subject": "sector", "symbol": "AAA", "type": "setup"},
    ],
)
def test_only_ticker_or_market_shapes_are_kept(db, ann, values):
    db.add(_analysis(ann.id, **values))
    with pytest.raises(IntegrityError):
        db.commit()


def test_a_key_is_unique_per_owner_and_a_number_per_analysis(db, ann):
    first = _analysis(ann.id, subject="market", type="market", period="daily", key="k")
    db.add(first)
    db.flush()
    version = dict(owner_id=ann.id, analysis_id=first.id, day="2024-01-02", title="t",
                   markdown="m", author="ann", content_hash="0" * 64)  # fmt: skip
    db.add(AnalysisVersion(id=uuid.uuid4(), number=1, **version))
    db.flush()
    db.add(AnalysisVersion(id=uuid.uuid4(), number=1, **version))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
    db.add_all([
        _analysis(ann.id, subject="market", type="market", period="daily", key="k"),
        _analysis(ann.id, subject="market", type="market", period="weekly", key="k"),
    ])  # fmt: skip
    with pytest.raises(IntegrityError):
        db.commit()


def test_backups_carry_the_research_folder():
    assert "research" in archive.FOLDERS
    assert archive.safe("research/0123abcd/20240102-000000-ab12.png")
    assert not archive.safe("research/../x")
