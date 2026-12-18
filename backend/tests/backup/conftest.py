"""A made-up journal, a made-up passphrase and temporary folders only."""

import os
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select

from app.backup import restore
from app.journal.models import Attachment, FillRecord, GroupingChoice, TradeRow
from app.journal.rebuild import rebuild
from app.storage import LocalStorage
from app.users import create_user

PASSPHRASE = "made-up passphrase for tests"
ROOT = Path(__file__).resolve().parents[3]
# pg_dump and pg_restore run next to the database, so their version always matches it
PG_EXEC = os.environ.get("PG_EXEC", f"docker-compose --project-directory {ROOT} exec -T db")


@pytest.fixture
def settings(live_settings, tmp_path):
    secrets = tmp_path / "secrets"
    secrets.mkdir()
    (secrets / "backup-passphrase").write_text(PASSPHRASE)
    backups = tmp_path / "drive"
    backups.mkdir()
    return live_settings.model_copy(
        update={
            "data_dir": tmp_path / "data",
            "secrets_dir": secrets,
            "backup_dir": backups,
            "pg_exec": PG_EXEC,
        }
    )


@pytest.fixture
def journal(db, settings):
    """One closed trade with a lesson and a screenshot, and one stored report."""
    ann = create_user(db, "ann", "made-up-password-1")
    for number, (side, price) in enumerate((("buy", 10), ("sell", 12))):
        db.add(
            FillRecord(
                owner_id=ann.id,
                broker="test",
                account="A1",
                symbol="AAA",
                instrument_type="STK",
                side=side,
                quantity=Decimal(5),
                price=Decimal(price),
                commission=Decimal(1),
                executed_at=datetime(2024, 3, 4 + number, 15, tzinfo=UTC),
                execution_ref=f"e{number}",
                source="manual",
            )
        )
    db.flush()
    # a merge or split the trader made (0016): the buy joins a chosen entry
    bought = db.scalar(select(FillRecord).where(FillRecord.side == "buy"))
    db.add(GroupingChoice(owner_id=ann.id, fill_id=bought.id, group_key="group:made-up",
                          author="ann"))  # fmt: skip
    db.flush()
    rebuild(db, ann.id, "test", "A1", "AAA")
    trade = db.scalar(select(TradeRow))
    trade.lesson = "made-up lesson"
    storage = LocalStorage(settings.data_dir)
    name, digest = storage.save(f"attachments/{ann.id}", b"made-up picture", ".png")
    storage.save("reports", b"<made-up-report/>", ".xml")
    db.add(
        Attachment(
            owner_id=ann.id,
            trade_id=trade.id,
            name=name,
            content_type="image/png",
            size=15,
            content_hash=digest,
        )
    )
    db.commit()
    return {"owner": ann.id, "picture": name}


@pytest.fixture
def fresh(settings, tmp_path):
    """A second, empty database and folder, as on a new machine."""
    target = settings.model_copy(
        update={"db_name": "journal_restore_tests", "data_dir": tmp_path / "new-mac"}
    )
    restore.drop_database(settings, target.db_name)
    restore.create_database(settings, target.db_name)
    yield target
    restore.drop_database(settings, target.db_name)
