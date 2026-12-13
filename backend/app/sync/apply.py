"""Adds one report to the journal. The caller commits; a failure changes nothing.

Applying reports again, or in another order, gives the same records: each record
remembers when the report that set it was made, and an older one never wins.
"""

from dataclasses import asdict
from decimal import Decimal

from app.journal.models import BorrowFeeRow, FillRecord, TradeRow, TrancheRow
from app.journal.rebuild import rebuild
from app.journal.store import lock, owned
from app.models import now
from app.sync.connector import SyncError
from app.sync.models import (
    AccountValue,
    CashRow,
    PositionRow,
    RateRow,
    RawReport,
    SyncChange,
)

# more executions than this vanishing at once means the report is wrong, not the trades
MOST_CANCELLED = 5
FILL_VALUES = (
    "symbol",
    "instrument_type",
    "side",
    "quantity",
    "price",
    "commission",
    "currency",
    "executed_at",
    "order_ref",
)


def _stored(value):
    """The value as the database will return it, so it compares equal next time."""
    return value.quantize(Decimal("1e-8")) if isinstance(value, Decimal) else value


def _values(item, names):
    found = asdict(item)
    return {name: _stored(found[name]) for name in names}


def _text(value):
    if isinstance(value, Decimal):
        return f"{value.normalize():f}"
    return None if value is None else str(value)


def _log(db, owner_id, row, kind, old=None, new=None):
    db.add(SyncChange(owner_id=owner_id, fill_id=row.id, kind=kind, old=old, new=new))


def apply(db, owner_id, broker, report):
    """Return what changed."""
    lock(db, owner_id)
    query = owned(RawReport, owner_id).where(RawReport.broker == broker)
    later = [r for r in db.scalars(query) if r.generated_at > report.generated_at]

    def superseded(account, day):
        """Does a newer report cover this day? Then it decides what exists on it."""
        return any(account in r.accounts and r.period_from <= day <= r.period_to for r in later)

    counts = dict.fromkeys(
        (
            "newFills",
            "changedFills",
            "cancelledFills",
            "restoredFills",
            "cashItems",
            "removedCash",
            "borrowFees",
        ),
        0,
    )
    affected = set()
    _fills(db, owner_id, broker, report, superseded, counts, affected)
    _borrow(db, owner_id, broker, report, counts, affected)
    _unmatched_cancellations(db, owner_id, broker, report)
    _cash(db, owner_id, broker, report, superseded, counts)
    _daily(db, owner_id, broker, report, superseded)
    db.flush()
    for position in sorted(affected):
        rebuild(db, owner_id, *position)
    return counts


def _unmatched_cancellations(db, owner_id, broker, report):
    """Say so when the broker cancels an execution the journal does not know.

    Cancelled executions stay stored, so a known one never warns. The text has no date,
    so the same cancellation seen on later days is listed once.
    """
    if not report.cancelled:
        return
    fills = owned(FillRecord, owner_id).where(FillRecord.broker == broker)
    known = {(r.account, r.execution_ref) for r in db.scalars(fills)}
    report.skipped += [
        f"A cancellation matched no stored execution ({ref})"
        for account, ref in report.cancelled
        if (account, ref) not in known
    ]


def record_report(db, owner_id, broker, report, path, digest):
    db.add(
        RawReport(
            owner_id=owner_id,
            broker=broker,
            path=path,
            sha256=digest,
            accounts=report.accounts,
            period_from=report.period_from,
            period_to=report.period_to,
            generated_at=report.generated_at,
        )
    )


def _fills(db, owner_id, broker, report, superseded, counts, affected):
    query = owned(FillRecord, owner_id).where(
        FillRecord.broker == broker,
        FillRecord.source == "synced",
        FillRecord.account.in_(report.accounts),
    )
    known = {(r.account, r.execution_ref): r for r in db.scalars(query)}
    cancelled = set(report.cancelled)
    seen = {(f.account, f.execution_ref): f for f in report.fills}

    def touch(row):
        affected.add((broker, row.account, row.symbol))

    def current(row):
        return not row.cancelled_at and report.generated_at >= row.reported_at

    def covered(row):
        return report.period_from <= row.report_day <= report.period_to

    reissued = _reissued(known, seen, cancelled, superseded, current, covered)
    renamed_symbols = {}

    def cancel(row):
        row.cancelled_at, row.reported_at = now(), report.generated_at
        _log(db, owner_id, row, "cancelled")
        counts["cancelledFills"] += 1
        touch(row)

    for key, fill in seen.items():
        values = _values(fill, FILL_VALUES)
        row = known.get(key)
        # not listed by a newer report covering its day means it was cancelled since
        gone = key in cancelled or superseded(fill.account, fill.report_day)
        if row is None:
            row = known[key] = FillRecord(
                owner_id=owner_id,
                broker=broker,
                account=fill.account,
                execution_ref=fill.execution_ref,
                source="synced",
                report_day=fill.report_day,
                reported_at=report.generated_at,
                cancelled_at=now() if gone else None,
                **values,
            )
            db.add(row)
            counts["newFills"] += 1
            touch(row)
            continue
        if report.generated_at < row.reported_at:
            continue
        old = {n: getattr(row, n) for n in values if getattr(row, n) != values[n]}
        before = {n: _text(v) for n, v in old.items()}
        after = {n: _text(values[n]) for n in old}
        if key in reissued:
            before["execution_ref"], after["execution_ref"] = reissued[key], key[1]
        if after:
            touch(row)  # the position it leaves
            _log(db, owner_id, row, "changed", before, after)
            if "symbol" in old:
                renamed_symbols[str(row.id)] = values["symbol"]
            for name in old:
                setattr(row, name, values[name])
            counts["changedFills"] += 1
            touch(row)
        if row.cancelled_at and not gone:
            row.cancelled_at = None
            _log(db, owner_id, row, "restored")
            counts["restoredFills"] += 1
            touch(row)
        row.report_day, row.reported_at = fill.report_day, report.generated_at

    db.flush()
    _follow_symbols(db, owner_id, broker, renamed_symbols)
    for key in cancelled:
        if key in known and current(known[key]):
            cancel(known[key])
    vanished = [
        row for key, row in known.items() if key not in seen and current(row) and covered(row)
    ]
    if len(vanished) > MOST_CANCELLED:
        raise SyncError(
            f"The report no longer lists {len(vanished)} executions it covers; "
            "nothing was changed. Check the Flex query."
        )
    for row in vanished:
        cancel(row)


def _reissued(known, seen, cancelled, superseded, current, covered):
    """A broker may give a corrected execution a new reference; keep it the same fill.

    Its notes and stops hang on the fill, so the stored one takes the new reference.
    Return {new key: old reference}.
    """
    fresh = {
        key: fill
        for key, fill in seen.items()
        if key not in known and key not in cancelled and not superseded(key[0], fill.report_day)
    }
    gone = [
        (key, row)
        for key, row in known.items()
        if key not in seen and current(row) and (key in cancelled or covered(row))
    ]
    found = {}
    for old_key, row in sorted(gone, key=lambda pair: pair[0]):
        same = [
            key
            for key, f in fresh.items()
            if f.account == row.account
            and f.series
            and row.execution_ref.rpartition(".")[0] == f.series
        ] or [
            key
            for key, f in fresh.items()
            if f.account == row.account
            and f.order_ref
            and (f.order_ref, f.executed_at, f.side, f.symbol, _stored(f.quantity))
            == (row.order_ref, row.executed_at, row.side, row.symbol, row.quantity)
        ]
        if same:
            key = min(same)
            del fresh[key], known[old_key]
            found[key], row.execution_ref, known[key] = row.execution_ref, key[1], row
    return found


def _follow_symbols(db, owner_id, broker, renamed):
    """A new ticker: entries whose fills all took it move with them, keeping notes and stops."""
    if not renamed:
        return
    moved = set()
    query = owned(TrancheRow, owner_id).where(TrancheRow.broker == broker)
    for tranche in db.scalars(query):
        symbols = {renamed.get(i) for i in tranche.fill_ids}
        if len(symbols) != 1 or None in symbols:
            continue
        tranche.symbol = symbols.pop()
        if tranche.trade_id:
            moved.add(tranche.trade_id)
            trade = db.scalar(owned(TradeRow, owner_id).where(TradeRow.id == tranche.trade_id))
            trade.symbol = tranche.symbol
    db.flush()
    # entries that kept the old ticker are let go, for the trade under that ticker to take up
    for trade_id in moved:
        trade = db.scalar(owned(TradeRow, owner_id).where(TradeRow.id == trade_id))
        for tranche in db.scalars(
            owned(TrancheRow, owner_id).where(TrancheRow.trade_id == trade_id)
        ):
            if tranche.symbol != trade.symbol:
                tranche.trade_id = None


def _upsert(db, existing, key, values, make, reported_at):
    """Add or update one record; return True if something the broker says changed."""
    row = existing.get(key)
    if row is None:
        existing[key] = row = make(reported_at=reported_at, **values)
        db.add(row)
        return True
    if reported_at < (row.reported_at or reported_at):
        return False
    changed = any(getattr(row, name) != value for name, value in values.items())
    for name, value in values.items():
        setattr(row, name, value)
    row.reported_at = reported_at
    return changed


def _borrow(db, owner_id, broker, report, counts, affected):
    totals = {}
    for fee in report.borrow:
        key = (fee.account, fee.symbol, fee.day)
        totals[key] = totals.get(key, Decimal(0)) + fee.amount
    query = owned(BorrowFeeRow, owner_id).where(BorrowFeeRow.broker == broker)
    existing = {(r.account, r.symbol, r.fee_date): r for r in db.scalars(query)}
    for (account, symbol, day), amount in totals.items():
        values = dict(
            broker=broker, account=account, symbol=symbol, fee_date=day, amount=_stored(amount)
        )
        if _upsert(
            db,
            existing,
            (account, symbol, day),
            values,
            lambda **v: BorrowFeeRow(owner_id=owner_id, **v),
            report.generated_at,
        ):
            counts["borrowFees"] += 1
            affected.add((broker, account, symbol))


def _cash(db, owner_id, broker, report, superseded, counts):
    query = owned(CashRow, owner_id).where(CashRow.broker == broker)
    existing = {(r.account, r.reference): r for r in db.scalars(query)}
    cancelled = set(report.cancelled_cash)
    listed = {(i.account, i.reference): i for i in report.cash}
    for key in cancelled:
        listed.pop(key, None)

    removed = [
        key
        for key, row in existing.items()
        if key not in listed
        and row.account in report.accounts
        and row.reported_at <= report.generated_at
        and (key in cancelled or report.period_from <= row.report_day <= report.period_to)
    ]
    if len(set(removed) - cancelled) > MOST_CANCELLED:
        raise SyncError(
            f"The report no longer lists {len(removed)} cash items it covers; "
            "nothing was changed. Check the Flex query."
        )
    for key in removed:
        db.delete(existing.pop(key))
        counts["removedCash"] += 1

    for key, item in listed.items():
        if key not in existing and superseded(item.account, item.report_day):
            continue
        values = {name: _stored(value) for name, value in asdict(item).items()}
        if _upsert(
            db,
            existing,
            key,
            values | {"broker": broker},
            lambda **v: CashRow(owner_id=owner_id, **v),
            report.generated_at,
        ):
            counts["cashItems"] += 1


def _daily(db, owner_id, broker, report, superseded):
    """Positions, account values and currency rates: one record per day."""
    query = owned(AccountValue, owner_id).where(AccountValue.broker == broker)
    values = {(r.account, r.day): r for r in db.scalars(query)}
    for item in report.values:
        fields = {name: _stored(value) for name, value in asdict(item).items()}
        _upsert(
            db,
            values,
            (item.account, item.day),
            fields | {"broker": broker},
            lambda **v: AccountValue(owner_id=owner_id, **v),
            report.generated_at,
        )

    rates = {(r.currency, r.day): r for r in db.scalars(owned(RateRow, owner_id))}
    for item in report.rates:
        _upsert(
            db,
            rates,
            (item.currency, item.day),
            {"currency": item.currency, "day": item.day, "to_usd": _stored(item.to_usd)},
            lambda **v: RateRow(owner_id=owner_id, **v),
            report.generated_at,
        )

    query = owned(PositionRow, owner_id).where(PositionRow.broker == broker)
    positions = {(r.account, r.day, r.symbol): r for r in db.scalars(query)}
    listed = {(i.account, i.day, i.symbol) for i in report.positions}
    for key, row in list(positions.items()):
        covered = row.account in report.accounts and (
            report.period_from <= row.day <= report.period_to
        )
        # no longer listed for a day this newer report covers
        if covered and key not in listed and row.reported_at <= report.generated_at:
            db.delete(row)
            del positions[key]
    for item in report.positions:
        key = (item.account, item.day, item.symbol)
        if key not in positions and superseded(item.account, item.day):
            continue
        fields = {name: _stored(value) for name, value in asdict(item).items()}
        _upsert(
            db,
            positions,
            (item.account, item.day, item.symbol),
            fields | {"broker": broker},
            lambda **v: PositionRow(owner_id=owner_id, **v),
            report.generated_at,
        )
