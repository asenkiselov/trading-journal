"""What a backup says about itself, so a restore can be checked against it."""

from decimal import Decimal

from sqlalchemy import select, text

from app.journal import views
from app.models import User
from app.sync.models import CashRow

# sessions are left out of the dump; the record of backups is about this machine
NOT_COUNTED = {"alembic_version", "backup_runs"}


def counts(connection):
    names = connection.scalars(
        text("select tablename from pg_tables where schemaname = 'public' order by tablename")
    ).all()
    return {
        name: connection.scalar(text(f'select count(*) from "{name}"'))  # noqa: S608
        for name in names
        if name not in NOT_COUNTED
    }


def totals(db):
    """Money totals by username."""
    found = {}
    for user in db.scalars(select(User).order_by(User.username)):
        # trade money does not depend on how a trade is split into entries, and a database not
        # yet upgraded has no grouping choices (0016)
        journal = views.Journal(db, user.id, with_choices=False)
        results = [journal.evaluate(row)[1] for row in journal.rows() if row.voided_at is None]
        zero = Decimal(0)
        # only the amounts: a database not yet upgraded lacks the newer columns
        cash = db.scalars(select(CashRow.amount).where(CashRow.owner_id == user.id)).all()
        found[user.username] = {
            "trades": len(results),
            "gross": views.money(sum((r.gross for r in results), zero)),
            "fees": views.money(sum((r.fees for r in results), zero)),
            "net": views.money(sum((r.net_cents for r in results), zero)),
            "cash": views.money(sum(cash, zero)),
        }
    return found
