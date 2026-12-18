"""Puts stored records and worked-out figures together for the API."""

from dataclasses import replace
from datetime import UTC
from decimal import ROUND_HALF_UP, Decimal, localcontext

from app.journal import results, store
from app.journal.grouping import group, trade_date
from app.journal.models import (
    Attachment,
    BorrowFeeRow,
    ExitReason,
    FillRecord,
    MistakeTag,
    Setup,
    TradeMistakeTag,
    TradeRow,
    TrancheRow,
)


def number(value, places=8):
    """Plain text without trailing zeros."""
    if value is None:
        return None
    text = _rounded(value, Decimal(1).scaleb(-places))
    return text.rstrip("0").rstrip(".") if "." in text else text


def money(value):
    return None if value is None else _rounded(value, results.CENT)


def _rounded(value, step):
    # a tiny risk can make R very large; give rounding room for it
    with localcontext(prec=60):
        return format(value.quantize(step, ROUND_HALF_UP), "f")


def _entered(entries):
    shares = {}
    for e in entries:
        shares[str(e.fill_id)] = shares.get(str(e.fill_id), 0) + e.quantity
    return [{"fillId": i, "quantity": number(q)} for i, q in shares.items()]


class Journal:
    """One owner's trades, worked out once per request."""

    def __init__(self, db, owner_id, with_choices=True):
        self.db, self.owner_id = db, owner_id
        self.records = {r.id: r for r in db.scalars(store.owned(FillRecord, owner_id))}
        self.adjustments = store.adjustments_by_fill(db, owner_id)
        self.fills = store.counted(
            db, owner_id, self.records.values(), with_choices, self.adjustments
        )
        self.trades, self.not_scored = group(list(self.fills.values()))
        self.by_opening = {
            (t.opening_fill_id, t.opening_part): i for i, t in enumerate(self.trades)
        }
        self.borrow_fees = [
            results.BorrowFee(r.broker, r.account, r.symbol, r.fee_date, r.amount)
            for r in db.scalars(store.owned(BorrowFeeRow, owner_id))
        ]
        self.borrow, _ = results.assign_borrow_fees(self.trades, self.borrow_fees)
        self.stops = store.stop_history(db, owner_id)
        self.tranches = {}  # trade id -> its tranche rows
        for row in db.scalars(store.owned(TrancheRow, owner_id)):
            self.tranches.setdefault(row.trade_id, []).append(row)
        self.setups = {s.id: s for s in db.scalars(store.owned(Setup, owner_id))}
        self.reasons = {r.id: r for r in db.scalars(store.owned(ExitReason, owner_id))}
        self.tags = {t.id: t for t in db.scalars(store.owned(MistakeTag, owner_id))}
        self.trade_tags = {}  # trade id -> tag ids
        for link in db.scalars(store.owned(TradeMistakeTag, owner_id)):
            self.trade_tags.setdefault(link.trade_id, []).append(link.tag_id)
        self.attachments = {}  # trade id -> rows, oldest first
        query = store.owned(Attachment, owner_id).order_by(Attachment.seq)
        for attachment in db.scalars(query):
            self.attachments.setdefault(attachment.trade_id, []).append(attachment)

    def exit_reason_name(self, row):
        reason = self.reasons.get(row.exit_reason_id)
        return reason and reason.name

    def mistake_tag_names(self, row):
        return sorted(self.tags[i].name for i in self.trade_tags.get(row.id, []))

    def screenshots(self, row):
        return len(self.attachments.get(row.id, []))

    def fingerprint(self, trade):
        """What the trade is made of; a different list means it has changed."""
        # how much of each fill is this trade's: a fill can be shared with the next one
        portions = {}
        for tranche in trade.tranches:
            for entry in tranche.entries:
                portions[entry.fill_id] = portions.get(entry.fill_id, 0) + entry.quantity
            for match in tranche.matches:
                portions[match.exit_fill_id] = portions.get(match.exit_fill_id, 0) + match.quantity
        lines = []
        for fill_id, portion in portions.items():
            fill = self.fills[fill_id]
            values = (portion, fill.quantity, fill.price, fill.commission)
            at = fill.executed_at.astimezone(UTC).isoformat()
            lines.append("|".join((str(fill_id), *map(number, values), at)))
        return sorted(lines)

    def rows(self):
        query = store.owned(TradeRow, self.owner_id)
        return [row for row in self.db.scalars(query) if self.visible(row)]

    def visible(self, row):
        """A trade whose fills no longer count is kept for the user's entries, not shown."""
        return row.voided_at is not None or (row.opening_fill_id, row.opening_part) in (
            self.by_opening
        )

    def grouped(self, row):
        """The trade as worked out from its fills; a voided one from the fills it held."""
        if row.voided_at is None:
            index = self.by_opening[row.opening_fill_id, row.opening_part]
            return self.trades[index], index
        kept = [
            replace(self.fills[i], voided=False)
            for i, r in self.records.items()
            if r.void_trade_id == row.id
        ]
        return group(kept)[0][0], None

    def evaluate(self, row):
        """(trade, result, stop events by tranche key, tranche row id by tranche key)"""
        trade, index = self.grouped(row)
        rows, events, ids = self.tranches.get(row.id, []), {}, {}
        for tranche in trade.tranches:
            entries = {str(e.fill_id) for e in tranche.entries}
            found = max(rows, key=lambda r: len(entries & set(r.fill_ids)), default=None)
            if found and entries & set(found.fill_ids):
                ids[tranche.key] = found.id
            events[tranche.key] = self.stops.get(ids.get(tranche.key), [])
        result = results.evaluate(
            trade,
            {key: [store.as_stop(e) for e in found] for key, found in events.items()},
            has_setup=bool(row.setup_id and row.setup_confirmed),
            no_plan=row.no_plan,
            conflict=bool(row.conflict),
            borrow={t.key: self.borrow.get((index, t.key), Decimal(0)) for t in trade.tranches},
        )
        return trade, result, events, ids

    def summary(self, row, trade, result):
        setup = self.setups.get(row.setup_id)
        status = "voided" if row.voided_at else "open" if trade.is_open else "closed"
        closed = trade.closed_at
        return {
            "id": str(row.id),
            "broker": row.broker,
            "account": row.account,
            "symbol": row.symbol,
            "direction": row.direction,
            "status": status,
            "needsReview": result.needs_review and not row.voided_at,
            "setup": setup
            and {
                "id": str(setup.id),
                "name": setup.name,
                "author": row.setup_author,
                "confirmed": row.setup_confirmed,
            },
            "noPlan": row.no_plan,
            "entryDate": trade_date(trade.opened_at).isoformat(),
            "exitDate": closed and trade_date(closed).isoformat(),
            "holdDays": result.hold_days,
            "quantity": number(result.quantity),
            "openQuantity": number(result.open_quantity),
            "avgEntry": number(result.avg_entry),
            "avgExit": number(result.avg_exit),
            "gross": money(result.gross),
            "fees": money(result.fees),
            "net": money(result.net_cents),
            "risk": money(result.risk),
            "r": None if row.voided_at else number(result.r, 4),
            "pnlPercent": number(result.pnl_percent, 4),
            "cost": money(result.cost),
            "netPercent": number(result.net / result.cost, 4),
            "notes": row.notes,
            "mistakeTags": self.mistake_tag_names(row),
            "changedSinceReview": bool(
                row.reviewed_fills
                and not row.voided_at
                and row.reviewed_fills != self.fingerprint(trade)
            ),
            "result": result.result,
            "error": result.error,
            "conflict": row.conflict,
            "voidReason": row.void_reason,
        }

    def detail(self, row):
        trade, result, events, ids = self.evaluate(row)
        entries = {t.key: t.entries for t in trade.tranches}
        tranches = [
            {
                "id": str(ids[p.key]) if p.key in ids else None,
                "key": p.key,
                "quantity": number(p.quantity),
                "openQuantity": number(p.open_quantity),
                "avgEntry": number(p.avg_entry),
                "gross": money(p.gross),
                "fees": money(p.fees),
                "net": money(p.net_cents),
                "risk": money(p.risk),
                "r": None if row.voided_at else number(p.r, 4),
                "originalStop": number(p.original_stop),
                "currentStop": number(p.current_stop),
                "stopConfirmed": p.stop_confirmed,
                "estimated": p.estimated,
                "stops": [stop_view(e) for e in events[p.key]],
                # its opening fills, for a merge or split (TRD-P1-001)
                "fillIds": list(dict.fromkeys(str(e.fill_id) for e in entries[p.key])),
                # the shares each fill put into this entry: a fill that closed the trade before
                # opens this one with only part of its shares
                "entries": _entered(entries[p.key]),
            }
            for p in result.tranches
        ]
        fill_ids = list(dict.fromkeys(trade.fill_ids))
        return self.summary(row, trade, result) | {
            "exitReasonId": row.exit_reason_id and str(row.exit_reason_id),
            "exitReason": self.exit_reason_name(row),
            "mistakeTagIds": sorted(str(i) for i in self.trade_tags.get(row.id, [])),
            "lesson": row.lesson,
            "screenshots": [attachment_view(a) for a in self.attachments.get(row.id, [])],
            "tranches": tranches,
            "fills": [self.fill_view(i) for i in fill_ids],
            "agentEntries": self.agent_entries(row),
        }

    def agent_entries(self, row):
        """Values agents offered for this trade that wait for the user (API-P0-012)."""
        # imported here: the agents package builds on the journal
        from app.agents import entries
        from app.agents.models import AgentEntry

        query = entries.pending_query(self.owner_id).where(AgentEntry.trade_id == row.id)
        return [entries.view(e) for e in self.db.scalars(query.order_by(AgentEntry.seq))]

    def fill_view(self, fill_id):
        record, fill = self.records[fill_id], self.fills[fill_id]
        return {
            "id": str(record.id),
            "symbol": record.symbol,
            "instrumentType": record.instrument_type,
            "side": record.side,
            "quantity": number(fill.quantity),
            "price": number(fill.price),
            "commission": number(fill.commission),
            "executedAt": fill.executed_at.isoformat(),
            "source": record.source,
            "original": {
                "quantity": number(record.quantity),
                "price": number(record.price),
                "commission": number(record.commission),
                "executedAt": record.executed_at.isoformat(),
            },
            "adjustments": [
                {
                    "quantity": number(a.quantity),
                    "price": number(a.price),
                    "commission": number(a.commission),
                    "executedAt": a.executed_at and a.executed_at.isoformat(),
                    "reason": a.reason,
                    "createdAt": a.created_at.isoformat(),
                }
                for a in self.adjustments.get(fill_id, [])
            ],
        }


def attachment_view(attachment):
    return {
        "id": str(attachment.id),
        "contentType": attachment.content_type,
        "size": attachment.size,
        "createdAt": attachment.created_at.isoformat(),
    }


def stop_view(event):
    return {
        "id": str(event.id),
        "kind": event.kind,
        "price": number(event.price),
        "effectiveAt": event.effective_at.isoformat(),
        "author": event.author,
        "confirmed": event.confirmed,
        "estimated": event.estimated,
        "reason": event.reason,
    }
