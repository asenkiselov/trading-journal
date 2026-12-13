"""Spec 2 section 7, over generated reports."""

import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.journal import views
from app.journal.models import (
    Attachment,
    BorrowFeeRow,
    ExitReason,
    FillRecord,
    MistakeTag,
    StopEvent,
    TradeMistakeTag,
    TradeRow,
    TrancheRow,
)
from app.models import Base
from app.sync import run
from app.sync.apply import apply, record_report
from app.sync.ibkr import IbkrConnector
from app.sync.ibkr.client import download
from app.sync.ibkr.report import parse
from app.sync.models import CashRow, ConnectionRow, PositionRow, SyncRun
from app.sync.status import position_differences
from app.users import create_user
from tests.sync.fixtures import borrow, cash, position, report, statement, trade, value

FEW = settings(
    max_examples=20,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
DAYS = [date(2024, 3, 4) + timedelta(days=n) for n in range(4)]
SYMBOLS = ["AAA", "BBB"]


@st.composite
def histories(draw):
    """What the broker knows, and reports of parts of it made at increasing times.

    A later report may show a corrected price, the same execution under a new reference,
    or no longer list a cancelled one.
    """
    truth = {
        f"e{n}.01": {
            "day": draw(st.sampled_from(DAYS)),
            "symbol": draw(st.sampled_from(SYMBOLS)),
            "side": draw(st.sampled_from(["BUY", "SELL"])),
            "quantity": draw(st.integers(1, 5)),
            "price": draw(st.integers(1, 9)),
        }
        for n in range(draw(st.integers(1, 5)))
    }
    reports = []
    for number in range(draw(st.integers(1, 4))):
        if number:
            ref = draw(st.sampled_from(sorted(truth) or [None]))
            change = draw(st.sampled_from(["none", "price", "reissue", "cancel"]))
            if ref and change == "price":
                truth[ref] = truth[ref] | {"price": truth[ref]["price"] + 1}
            if ref and change == "reissue":
                stem, _, revision = ref.rpartition(".")
                truth[f"{stem}.{int(revision) + 1:02d}"] = truth.pop(ref) | {"price": 9}
            if ref and change == "cancel":
                del truth[ref]
        first, last = sorted(draw(st.tuples(st.sampled_from(DAYS), st.sampled_from(DAYS))))
        statements = []
        for day in (d for d in DAYS if first <= d <= last):
            stamp = f"{day:%Y%m%d}"
            statements.append(
                statement(
                    day=stamp,
                    trades=[
                        trade(
                            ref,
                            f["side"],
                            f["quantity"],
                            f["price"],
                            day=stamp,
                            symbol=f["symbol"],
                            order=ref.split(".")[0],
                        )
                        for ref, f in truth.items()
                        if f["day"] == day
                    ],
                    cash=[cash(f"c{stamp}", "Dividends", "1", day=stamp)],
                    borrow=[borrow("BBB", "-1", day=stamp)],
                    positions=[position("AAA", "2", day=stamp)],
                    values=[value("100", day=stamp)],
                )
            )
        reports.append(report(*statements, generated=f"2024031{number};120000"))
    return reports


def order_of(raw):
    """Which report this is, for a readable failure."""
    found = parse(raw)
    listed = ",".join(f"{f.execution_ref}@{f.report_day.day}={f.price}" for f in found.fills)
    number = found.generated_at.day
    return f"#{number} {found.period_from.day}-{found.period_to.day} [{listed}]"


def fresh_owner(engine):
    with engine.begin() as connection:
        connection.execute(text("truncate users, sessions cascade"))
    with Session(engine) as db:
        return create_user(db, "ann", "made-up-password-1").id


def ingest(engine, owner, raw):
    with Session(engine) as db:
        found = parse(raw)
        apply(db, owner, "ibkr", found)
        record_report(db, owner, "ibkr", found, "reports/made-up.xml", "0" * 64)
        db.commit()


def records(engine):
    """Everything the broker said, without internal ids and times."""
    with Session(engine) as db:
        fills = {
            f.execution_ref: (f.symbol, f.side, f.quantity, f.price, f.report_day)
            for f in db.scalars(select(FillRecord))
            if not f.cancelled_at
        }
        fees = sorted((f.symbol, f.fee_date, f.amount) for f in db.scalars(select(BorrowFeeRow)))
        money = sorted((c.reference, c.amount) for c in db.scalars(select(CashRow)))
        held = sorted((p.day, p.symbol, p.quantity) for p in db.scalars(select(PositionRow)))
        return fills, fees, money, held


@FEW
@given(histories(), st.data())
def test_any_order_and_repeat_of_reports_gives_the_same_records(engine, reports, data):
    owner = fresh_owner(engine)
    for raw in reports:
        ingest(engine, owner, raw)
    expected = records(engine)

    owner = fresh_owner(engine)
    shuffled = data.draw(st.permutations(reports + reports))
    for raw in shuffled:
        ingest(engine, owner, raw)
    found = records(engine)
    for name, got, want in zip(
        ("fills", "fees", "cash", "positions"), found, expected, strict=True
    ):
        assert got == want, f"{name} differ in {[order_of(r) for r in shuffled]}"


@FEW
@given(histories())
def test_what_the_user_wrote_is_never_lost(engine, reports):
    owner = fresh_owner(engine)
    written = set()
    for number, raw in enumerate(reports):
        ingest(engine, owner, raw)
        with Session(engine) as db:
            for index, row in enumerate(db.scalars(select(TradeRow))):
                if not row.notes:
                    row.notes = f"note {number}.{index}"
                    written.add(row.notes)
            db.commit()
        with Session(engine) as db:
            kept = " ".join(f"{r.notes} {r.conflict}" for r in db.scalars(select(TradeRow)))
        assert all(note in kept for note in written)


def user_data(engine):
    with Session(engine) as db:
        return (
            sorted((r.notes, str(r.conflict)) for r in db.scalars(select(TradeRow))),
            sorted((e.price, e.kind) for e in db.scalars(select(StopEvent))),
        )


@FEW
@given(histories())
def test_stops_are_never_lost_or_left_out_of_sight(engine, reports):
    owner = fresh_owner(engine)
    ingest(engine, owner, reports[0])
    with Session(engine) as db:
        for tranche in db.scalars(select(TrancheRow)):
            db.add(
                StopEvent(
                    owner_id=owner,
                    tranche_id=tranche.id,
                    kind="original",
                    price=D("0.5"),
                    effective_at=datetime.now(UTC),
                    author="ann",
                )
            )
        db.commit()
    before = user_data(engine)[1]
    for raw in reports[1:]:
        ingest(engine, owner, raw)
    assert user_data(engine)[1] == before
    with Session(engine) as db:
        trades = {t.id: t.symbol for t in db.scalars(select(TradeRow))}
        for tranche in db.scalars(select(TrancheRow)):
            # an entry always shows on a trade of its own symbol, or on none and is flagged
            assert tranche.trade_id is None or trades[tranche.trade_id] == tranche.symbol


def reviews(engine):
    """Every lesson, tag and screenshot the user has, wherever it now hangs."""
    with Session(engine) as db:
        rows = db.scalars(select(TradeRow)).all()
        words = " ".join(f"{r.lesson} {r.conflict}" for r in rows)
        tags = {t.tag_id for t in db.scalars(select(TradeMistakeTag))}
        pictures = sorted(a.name for a in db.scalars(select(Attachment)))
    return words, tags, pictures


@FEW
@given(histories())
def test_no_sync_loses_a_review(engine, reports):
    owner = fresh_owner(engine)
    lessons, tagged, pictures, chosen = set(), set(), [], set()
    for number, raw in enumerate(reports):
        ingest(engine, owner, raw)
        with Session(engine) as db:
            available = [t.id for t in db.scalars(select(MistakeTag))]
            for index, row in enumerate(db.scalars(select(TradeRow))):
                if not row.lesson:
                    reason = db.scalars(select(ExitReason).order_by(ExitReason.name)).all()
                    row.exit_reason_id = reason[(number + index) % len(reason)].id
                    chosen.add(str(row.exit_reason_id))
                    row.lesson = f"lesson {number}.{index}."
                    lessons.add(row.lesson)
                    tag = available[(number + index) % len(available)]
                    if not db.get(TradeMistakeTag, (row.id, tag)):
                        db.add(TradeMistakeTag(owner_id=owner, trade_id=row.id, tag_id=tag))
                    tagged.add(tag)
                    pictures.append(f"{number}-{index}.png")
                    db.add(
                        Attachment(
                            owner_id=owner,
                            trade_id=row.id,
                            name=pictures[-1],
                            content_type="image/png",
                            size=1,
                            content_hash="0" * 64,
                        )
                    )
            db.commit()
        with Session(engine) as db:
            rows = db.scalars(select(TradeRow)).all()
            reasons = " ".join(f"{r.exit_reason_id} {r.conflict}" for r in rows)
        assert all(reason in reasons for reason in chosen)
        words, tags, kept = reviews(engine)
        assert all(lesson in words for lesson in lessons)
        assert tags >= tagged and kept == sorted(pictures)


@FEW
@given(histories(), st.data())
def test_a_sync_that_fails_part_way_changes_nothing(engine, reports, data):
    owner = fresh_owner(engine)
    ingest(engine, owner, reports[0])
    before = records(engine), user_data(engine)
    later = data.draw(st.sampled_from(reports))
    with Session(engine) as db:
        found = parse(later)
        apply(db, owner, "ibkr", found)
        record_report(db, owner, "ibkr", found, "reports/made-up.xml", "0" * 64)
        db.flush()
        db.rollback()  # as a sync does when a later piece of it fails
    assert (records(engine), user_data(engine)) == before


@FEW
@given(histories())
def test_every_fee_counts_once_or_is_unassigned(engine, reports):
    owner = fresh_owner(engine)
    for raw in reports + reports:
        ingest(engine, owner, raw)
    with Session(engine) as db:
        journal = views.Journal(db, owner)
        total = sum((f.amount for f in db.scalars(select(BorrowFeeRow))), D(0))
        days = len(db.scalars(select(BorrowFeeRow)).all())
    assert total == days  # one fee of 1 a day, however often it is reported
    assert sum(journal.borrow.values(), D(0)) <= total


@FEW
@given(histories())
def test_open_quantity_matches_the_broker_or_a_warning_exists(engine, reports):
    owner = fresh_owner(engine)
    for raw in reports:
        ingest(engine, owner, raw)
    with Session(engine) as db:
        journal = views.Journal(db, owner)
        last = max(p.day for p in db.scalars(select(PositionRow)))
        warned = {d["symbol"] for d in position_differences(db, owner, journal)}
        broker = {
            p.symbol: p.quantity
            for p in db.scalars(select(PositionRow).where(PositionRow.day == last))
        }
    for symbol in SYMBOLS:
        net = sum(
            (
                f.quantity if f.side == "buy" else -f.quantity
                for f in journal.fills.values()
                if f.symbol == symbol and not f.voided and f.executed_at.date() <= last
            ),
            D(0),
        )
        assert symbol in warned or net == broker.get(symbol, D(0))


TOKEN = "9876543210" * 2 + "9876"  # fake


def test_the_token_reaches_no_log_table_or_file(engine, live_settings, tmp_path, caplog):
    owner = fresh_owner(engine)
    with Session(engine) as db:
        connection = ConnectionRow(
            owner_id=owner, broker="ibkr", query_id="55", history_start=date(2024, 3, 1)
        )
        db.add(connection)
        db.commit()
        connection_id = connection.id
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "ibkr-flex").write_text(TOKEN)
    real = live_settings.model_copy(update={"secrets_dir": tmp_path / "secrets"})

    def refused(url):
        raise OSError(f"cannot open {url}")

    def echoed(url):
        return (
            "<FlexStatementResponse><Status>Fail</Status><ErrorCode>1012</ErrorCode>"
            f"<ErrorMessage>Token {TOKEN} expired</ErrorMessage></FlexStatementResponse>"
        ).encode()

    caplog.set_level(logging.DEBUG)
    for get in (refused, echoed):

        class Connector(IbkrConnector):
            @staticmethod
            def download(token, query_id, date_from, date_to, get=get):
                return download(token, query_id, date_from, date_to, get=get, sleep=lambda s: None)

        outcome = run.run_sync(engine, real, connection_id, Connector(), pause=lambda s: None)
        assert outcome == "failed"

    with engine.connect() as database:
        dump = "".join(
            str(database.execute(select(table)).all()) for table in Base.metadata.sorted_tables
        )
    files = b"".join(p.read_bytes() for p in (live_settings.data_dir).rglob("*.xml"))
    assert TOKEN not in dump + caplog.text and TOKEN.encode() not in files
    with Session(engine) as db:
        errors = [r.error for r in db.scalars(select(SyncRun).order_by(SyncRun.started_at))]
    assert "OSError" in errors[0] and "[token]" in errors[1]
