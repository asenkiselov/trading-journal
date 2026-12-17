"""What the import would do, worked out the same way for the preview and for Apply."""

import hashlib
import json
import re
from dataclasses import asdict
from datetime import date
from decimal import Decimal

from app.importer import match as matching
from app.importer.models import ImportRow, ImportSetup
from app.importer.workbook import SheetRow
from app.journal import store, views
from app.journal.grouping import trade_date
from app.journal.models import Setup
from app.journal.results import effective_original

# "N/A - ungated ...", also after a word such as SHORT or ADD (SYNC-P0-015)
NO_PLAN_TEXT = re.compile(r"(^|- )N/A\b", re.IGNORECASE)
MAX_NOTES = 10000
MONEY = ("shares", "entry_price", "stop", "commission", "borrow", "net", "exit_price")


def stored(row):
    """A parsed row as JSON keeps it: numbers as text."""
    data = asdict(row)
    for name in MONEY:
        data[name] = None if data[name] is None else str(data[name])
    data["entry_date"] = data["entry_date"] and data["entry_date"].isoformat()
    data["final_date"] = data["final_date"] and data["final_date"].isoformat()
    return data


def restored(data):
    values = dict(data)
    for name in MONEY:
        values[name] = None if values.get(name) is None else Decimal(values[name])
    values["entry_date"] = values["entry_date"] and date.fromisoformat(values["entry_date"])
    # rows stored before final dates were kept have none (D10a-1)
    final = values.get("final_date")
    values["final_date"] = final and date.fromisoformat(final)
    return SheetRow(**values)


class Plan:
    def __init__(self, db, owner_id):
        self.journal = views.Journal(db, owner_id)
        held = db.scalars(store.owned(ImportRow, owner_id).order_by(ImportRow.number)).all()
        self.records = [r for r in held if r.present]
        # notes the import itself wrote, by symbol, from any row it ever had
        self.written = {(r.data["ticker"], r.note_written) for r in held if r.note_written}
        self.rows = {r.key: restored(r.data) for r in self.records}
        self._entries()
        self.found = matching.match(
            [
                matching.Row(
                    r.key,
                    self.rows[r.key].ticker,
                    self.rows[r.key].direction,
                    self.rows[r.key].entry_date,
                    self.rows[r.key].shares,
                    self.rows[r.key].entry_price,
                    r.decision,
                    tuple(r.links or ()),
                    self.rows[r.key].problem,
                )
                for r in self.records
            ],
            [e for e, *_ in self.entries.values()],
        )
        self._mapping(db, owner_id)
        self._actions()

    def _entries(self):
        """{ref: (Entry, trade row, tranche, tranche row id, stop events)}, live trades only."""
        self.entries, self.evaluated = {}, {}
        for trade_row in self.journal.rows():
            if trade_row.voided_at:
                continue
            trade, result, events, ids = self.journal.evaluate(trade_row)
            self.evaluated[trade_row.id] = (trade_row, trade, result)
            for tranche in trade.tranches:
                ref = f"{trade_row.account}|{trade_row.symbol}|{tranche.key}"
                value = sum(e.quantity * e.price for e in tranche.entries)
                entry = matching.Entry(
                    ref,
                    str(trade_row.id),
                    trade_row.symbol,
                    trade_row.direction,
                    trade_date(tranche.entries[0].at),
                    tranche.quantity,
                    value / tranche.quantity,
                )
                self.entries[ref] = (
                    entry,
                    trade_row,
                    tranche,
                    ids.get(tranche.key),
                    events[tranche.key],
                )

    def _mapping(self, db, owner_id):
        """{text: (setup id, no plan)}, the user's choice before any preset."""
        chosen = {m.text: m for m in db.scalars(store.owned(ImportSetup, owner_id))}
        setups = db.scalars(store.owned(Setup, owner_id)).all()
        self.setup_names = {s.id: s.name for s in setups}
        by_name = {s.name.lower(): s.id for s in setups if not s.retired_at}
        live = set(by_name.values())
        self.mapping = {}
        for row in self.rows.values():
            text = row.setup
            if row.problem or text in self.mapping:
                continue
            found = chosen.get(text)
            if found and (found.setup_id in live or found.no_plan):
                value = (found.setup_id, found.no_plan)
            elif found and found.setup_id:
                value = (None, False)  # retired since it was chosen
            elif NO_PLAN_TEXT.search(text):
                value = (None, True)
            else:
                value = (by_name.get(text.lower()), False)
            self.mapping[text] = value

    def unmapped(self):
        return [text for text, value in self.mapping.items() if value == (None, False)]

    def matched(self):
        """{trade id: [(row record, row, refs)]}, rows in date order."""
        trades = {}
        for record in self.records:
            found = self.found[record.key]
            if found.status != "matched":
                continue
            trade_id = self.entries[found.entries[0]][1].id
            trades.setdefault(trade_id, []).append((record, self.rows[record.key], found.entries))
        for rows in trades.values():
            rows.sort(key=lambda item: (item[1].entry_date, item[1].number))
        return trades

    def _actions(self):
        self.trades = []
        for trade_id, rows in self.matched().items():
            trade_row, trade, _ = self.evaluated[trade_id]
            action = {
                "tradeId": trade_id,
                "stops": [],
                "rowNumbers": [row.number for _, row, _ in rows],
                "setupId": None,
                "noPlan": False,
                "notes": None,
                "kept": [],
                "problems": [],
                "rows": [record.id for record, *_ in rows],
            }
            self._stops(action, trade, rows)
            self._setup(action, trade_row, trade, rows)
            self._notes(action, trade_row, rows)
            self.trades.append(action)
        self.trades.sort(key=lambda a: str(a["tradeId"]))

    def _stops(self, action, trade, rows):
        offered = {}  # entry ref -> the rows that give it a stop
        for _, row, refs in rows:
            for ref in refs:
                if row.stop is not None:
                    offered.setdefault(ref, []).append(row)
        for ref, given in sorted(offered.items()):
            _, _, tranche, tranche_id, events = self.entries[ref]
            if tranche_id is None:
                continue
            original = effective_original([store.as_stop(e) for e in events])
            if original:
                if any(r.stop != original.price for r in given):
                    action["kept"].append("stop")
                continue
            if len({r.stop for r in given}) > 1:
                numbers = " and ".join(str(r.number) for r in given)
                action["problems"].append(
                    f"Rows {numbers} give one entry different stops; none was saved."
                )
                continue
            row = given[0]
            cost = sum(e.quantity * e.price for e in tranche.entries)
            long = trade.direction == "long"
            if (row.stop * tranche.quantity < cost) != long:
                side = "below" if long else "above"
                action["problems"].append(
                    f"Row {row.number}: the stop must be {side} the entry price."
                )
                continue
            action["stops"].append(
                {
                    "trancheId": tranche_id,
                    "price": row.stop,
                    "estimated": any(r.estimated for r in given),
                    "at": tranche.entries[0].at,
                }
            )

    def _setup(self, action, trade_row, trade, rows):
        """Only the entry's row decides. An add's row can disagree, never decide."""
        first = trade.tranches[0].key
        entry_rows, add_rows = [], []
        for _, row, refs in rows:
            is_entry = any(self.entries[x][2].key == first for x in refs)
            (entry_rows if is_entry else add_rows).append(row)
        others = {self.mapping[r.setup][0] for r in add_rows} - {None}
        if not entry_rows:
            if others and not (trade_row.setup_id or trade_row.no_plan):
                action["problems"].append("No row for its first entry yet, so no setup is set.")
            return
        meant = {self.mapping[r.setup] for r in entry_rows} - {(None, False)}
        if len(meant) > 1 or (meant and others - {setup for setup, _ in meant}):
            action["problems"].append("Its rows disagree about the setup; choose one on the trade.")
            return
        if not meant:
            return
        ((setup, no_plan),) = meant
        if trade_row.setup_id or trade_row.no_plan:
            if not (trade_row.setup_id == setup if setup else trade_row.no_plan):
                action["kept"].append("setup")
            return
        action["setupId"], action["noPlan"] = setup, no_plan

    def _notes(self, action, trade_row, rows):
        """Notes are only ever added to, and only to what the import itself wrote."""
        current = trade_row.notes
        parts = []
        for _, row, _ in rows:
            # a whole note, not merely words that appear inside a longer one
            held = f"\n\n{row.note}\n\n" in f"\n\n{current}\n\n"
            if row.note and row.note not in parts and not held:
                parts.append(row.note)
        if not parts:
            return
        if current and (trade_row.symbol, current) not in self.written:
            action["kept"].append("notes")
            return
        text = "\n\n".join([current, *parts] if current else parts)
        if len(text) > MAX_NOTES:
            text = text[:MAX_NOTES]
            action["problems"].append("The notes are too long; the end was left out.")
        if text != current:
            action["notes"] = text

    def changes(self):
        return sum(
            len(a["stops"]) + bool(a["setupId"]) + a["noPlan"] + (a["notes"] is not None)
            for a in self.trades
        )

    def token(self):
        """Changes whenever what Apply would do changes."""
        shown = json.dumps([self.trades, sorted(self.unmapped())], sort_keys=True, default=str)
        return hashlib.sha256(shown.encode()).hexdigest()
