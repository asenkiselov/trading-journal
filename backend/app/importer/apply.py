"""Writes what the plan says. The caller holds the owner lock and commits: all or nothing."""

from app.importer.models import ImportRow
from app.journal import store
from app.journal.deps import fetch
from app.journal.models import StopEvent, TradeRow
from app.journal.trades_api import settle_stops

AUTHOR = "workbook import"


def apply(db, owner_id, plan):
    for action in plan.trades:
        row = fetch(db, TradeRow, owner_id, action["tradeId"])
        for stop in action["stops"]:
            db.add(
                StopEvent(
                    owner_id=owner_id,
                    tranche_id=stop["trancheId"],
                    kind="original",
                    price=stop["price"],
                    effective_at=stop["at"],
                    author=AUTHOR,
                    estimated=stop["estimated"],
                )
            )
            settle_stops(db, owner_id, row, stop["trancheId"])
        if action["setupId"]:
            row.setup_id, row.setup_author, row.setup_confirmed = action["setupId"], AUTHOR, True
        if action["noPlan"]:
            row.no_plan = True
        if action["notes"] is not None:
            row.notes = action["notes"]
            held = store.owned(ImportRow, owner_id).where(ImportRow.id.in_(action["rows"]))
            for record in db.scalars(held):
                record.note_written = action["notes"]
    db.flush()
