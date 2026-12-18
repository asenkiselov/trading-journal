"""What the last sync did and what needs a look (SYNC-P0-010 to 012)."""

from decimal import Decimal

from sqlalchemy import func, select

from app.journal import results, store, views
from app.journal.grouping import trade_date
from app.journal.models import BorrowFeeRow, TradeRow
from app.sync.models import AccountValue, ConnectionRow, PositionRow, SyncRun

TOKEN_WARNING_DAYS = 14


def position_differences(db, owner_id, journal):
    """Each symbol where the app and the broker disagree at the end of the report's day."""
    query = (
        select(AccountValue.broker, AccountValue.account, func.max(AccountValue.day))
        .where(AccountValue.owner_id == owner_id)
        .group_by(AccountValue.broker, AccountValue.account)
        .order_by(AccountValue.broker, AccountValue.account)
    )
    found = []
    for broker, account, day in db.execute(query).all():
        app = {}
        for fill in journal.fills.values():
            mine = (fill.broker, fill.account) == (broker, account)
            if mine and not fill.voided and trade_date(fill.executed_at) <= day:
                signed = fill.quantity if fill.side == "buy" else -fill.quantity
                app[fill.symbol] = app.get(fill.symbol, Decimal(0)) + signed
        listed = store.owned(PositionRow, owner_id).where(
            PositionRow.broker == broker,
            PositionRow.account == account,
            PositionRow.day == day,
        )
        theirs = {r.symbol: r.quantity for r in db.scalars(listed)}
        for symbol in sorted(set(app) | set(theirs)):
            ours, broker_has = app.get(symbol, Decimal(0)), theirs.get(symbol, Decimal(0))
            if ours != broker_has:
                found.append(
                    {
                        "account": account,
                        "symbol": symbol,
                        "app": views.number(ours),
                        "broker": views.number(broker_has),
                        "date": day.isoformat(),
                    }
                )
    return found


def _token(connection, last, today):
    if last and last.auth_failed:
        return {"rejected": True}
    if connection and connection.token_expires:
        left = (connection.token_expires - today).days
        if left <= TOKEN_WARNING_DAYS:
            return {"daysLeft": left}
    return None


def _hidden(db, owner_id, journal):
    """Trades whose fills no longer count, with what the user had put on them."""
    found = []
    for row in db.scalars(store.owned(TradeRow, owner_id).order_by(TradeRow.created_at)):
        if journal.visible(row):
            continue
        setup = journal.setups.get(row.setup_id)
        stops = [e for t in journal.tranches.get(row.id, []) for e in journal.stops.get(t.id, [])]
        found.append(
            {
                "symbol": row.symbol,
                "account": row.account,
                "notes": row.notes,
                "setup": setup.name if setup else None,
                "stops": [views.number(e.price) for e in stops],
                "lesson": row.lesson,
                "exitReason": journal.exit_reason_name(row),
                "mistakeTags": journal.mistake_tag_names(row),
                "screenshots": journal.screenshots(row),
            }
        )
    return found


def _duplicate(journal, manual, copies):
    """The typed fill as it counts, so the user can judge it."""
    fill = journal.fills[manual.id]
    return {
        "manualFillId": str(manual.id),
        "syncedFillIds": [str(r.id) for r in copies],
        "symbol": manual.symbol,
        "side": manual.side,
        "quantity": views.number(fill.quantity),
        "price": views.number(fill.price),
        "executedAt": fill.executed_at.isoformat(),
    }


def status(db, owner_id, today):
    connection = db.scalar(store.owned(ConnectionRow, owner_id))
    runs = store.owned(SyncRun, owner_id).order_by(SyncRun.started_at.desc())
    last = db.scalar(runs.where(SyncRun.status != "running").limit(1))
    # a loaded file uses no token: only the service's own runs say whether it was refused
    service = runs.where(SyncRun.status != "running", SyncRun.source == "service")
    last_service = db.scalar(service.limit(1))
    good = db.scalar(runs.where(SyncRun.status == "ok").limit(1))
    # a run cut off by a crash has no finish time and is not an answer to anything
    finished = db.scalar(runs.where(SyncRun.finished_at.is_not(None)).limit(1))
    journal = views.Journal(db, owner_id)
    fees = [
        results.BorrowFee(r.broker, r.account, r.symbol, r.fee_date, r.amount)
        for r in db.scalars(store.owned(BorrowFeeRow, owner_id).order_by(BorrowFeeRow.fee_date))
    ]
    _, unassigned = results.assign_borrow_fees(journal.trades, fees)
    skipped = runs.where(SyncRun.status == "ok", SyncRun.skipped.is_not(None))
    return {
        "connected": connection is not None,
        "lastSuccess": good.finished_at.isoformat() if good else None,
        "periodFrom": good.period_from.isoformat() if good else None,
        "periodTo": good.period_to.isoformat() if good else None,
        "counts": good.counts if good else None,
        "lastError": last.error if last and last.status == "failed" else None,
        "lastFinished": finished.finished_at.isoformat() if finished else None,
        "lastStarted": finished.started_at.isoformat() if finished else None,
        "warnings": {
            "positions": position_differences(db, owner_id, journal),
            "unassignedFees": [
                {
                    "account": f.account,
                    "symbol": f.symbol,
                    "date": f.fee_date.isoformat(),
                    "amount": views.money(f.amount),
                }
                for f in unassigned
            ],
            "possibleDuplicates": [
                _duplicate(journal, manual, copies)
                for manual, copies in store.duplicates(journal.records.values(), journal.fills)
            ],
            "hiddenTrades": _hidden(db, owner_id, journal),
            # what was not stored stays missing, so it stays listed
            "skipped": sorted({line for r in db.scalars(skipped) for line in r.skipped}),
            "token": _token(connection, last_service, today),
        },
    }
