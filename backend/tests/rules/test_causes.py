"""What each result is about, merged stops, renamed tickers (RUL-P0-005, 008, 009)."""

import random
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import select

from app.journal.models import StopEvent
from app.rules import entry, evaluate
from app.rules.bans import ticker_key
from app.rules.facts import Rename
from app.rules.limits import LimitHistory, Saved
from app.rules.models import MergedStop, TickerBan
from tests.journal.helpers import detail, trades
from tests.rules.factories import START, facts, fill, last_moment, stop, tier, trade_of
from tests.rules.test_properties import given_limits, journals, limits
from tests.sync.fixtures import report, statement, trade

ONE = [fill("buy", 10, 50, order="o1", number=1)]


def causes(found, mine):
    return [(c.rule, c.cause) for c in evaluate.checks(found, mine)]


# causes


@settings(max_examples=100, deadline=None)
@given(journals(), limits, st.randoms())
def test_every_result_of_a_trade_has_a_cause_of_its_own(journal, limit_set, rng: random.Random):
    fills, stops = journal
    found = facts(fills, stops, limits=given_limits(limit_set))
    before = {t.id: causes(found, t) for t in found.trades}
    for pairs in before.values():
        assert len(pairs) == len(set(pairs))
        assert all(
            cause == "trade" or cause.split(":")[0] in ("entry", "stop") for _, cause in pairs
        )
    rng.shuffle(fills)
    again = facts(fills, stops, limits=given_limits(limit_set))
    assert {t.id: causes(again, t) for t in again.trades} == before


def test_a_cause_names_the_entry_or_the_stop_move():
    fills = [*ONE, fill("buy", 10, 51, 1, order="o2", number=2)]
    move = stop(44, "move", 2)
    found = facts(fills, {"o1": [stop(45), move], "o2": [stop(45)]})
    mine = trade_of(found)
    mine.rows = {"o1": "row-1", "o2": "row-2"}
    pairs = causes(found, mine)
    assert ("riskPerTrade", "entry:row-1") in pairs and ("riskPerTrade", "entry:row-2") in pairs
    assert ("stopMoved", f"stop:{move.id}") in pairs
    assert ("totalOpenRisk", f"stop:{move.id}") in pairs
    assert ("openPositions", "trade") in pairs


# open risk after a stop move (P0-005)


def test_only_a_move_away_from_profit_is_judged_for_open_risk():
    limit_set = tier(total_open_risk="0.1")
    for price, expected in ((46, []), (44, ["break"])):
        move = stop(price, "move", 1)
        history = LimitHistory([Saved(START - timedelta(days=9), limit_set)])
        found = facts(ONE, {"o1": [stop(45), move]}, limits=history)
        results = evaluate.checks(found, trade_of(found))
        after = [c for c in results if c.rule == "totalOpenRisk" and c.cause.startswith("stop:")]
        assert [c.status for c in after] == expected


# merged stops (P0-008)


def from_elsewhere(event, history="other", into="here", after=5):
    return replace(
        event, history=history, merged_into=into, merged_at=START + timedelta(days=after)
    )


def judged(*stops):
    found = facts(ONE, {"o1": list(stops)})
    return [(c.status, c.limit, c.actual) for c in entry.stop_moves(found, trade_of(found))]


def test_moves_of_two_merged_entries_are_judged_in_their_own_history():
    own = [stop(45), stop(47, "move", 1)]
    other = [from_elsewhere(stop(40)), from_elsewhere(stop(42, "move", 2))]
    settled = stop(44, "correction", 6)
    # against the corrected stop, as a correction says what the first stop really was
    assert judged(*own, *other, settled) == [("ok", 44, 47), ("ok", 40, 42)]
    lower = [from_elsewhere(stop(40)), from_elsewhere(stop(39, "move", 2))]
    assert judged(*own, *lower, settled)[1] == ("break", 40, 39)


def test_a_correction_that_settles_a_merge_does_not_condemn_an_earlier_move():
    """Whichever of the two entries is the one kept: 40 to 42 was a raise when it was made."""
    other = [from_elsewhere(stop(45)), from_elsewhere(stop(47, "move", 2))]
    settled = stop(44, "correction", 6)
    assert judged(stop(40), stop(42, "move", 1), *other, settled)[0] == ("ok", 40, 42)
    assert judged(stop(40), stop(39, "move", 1), *other, settled)[0] == ("break", 44, 39)
    # and a correction still says that a move was a raise after all
    typo = [stop(54), stop(47, "move", 1)]
    assert judged(*typo, *other, stop(45, "correction", 6))[0] == ("ok", 45, 47)


def test_correcting_a_typing_error_after_a_merge_counts_as_without_the_merge():
    """Both entries had the same stop, so the correction did not choose between them."""
    other = from_elsewhere(stop(45))
    moved = [stop(45), stop(46, "move", 1)]
    assert judged(*moved, stop(48, "correction", 6)) == [("break", 48, 46)]
    assert judged(*moved, other, stop(48, "correction", 6)) == [("break", 48, 46)]
    # corrected first, and only then did an entry with another stop come in
    late = from_elsewhere(stop(44), "late", after=9)
    both = [stop(48, "correction", 6), late, stop(49, "correction", 12)]
    assert judged(*moved, other, *both) == [("break", 49, 46)]


def test_an_estimated_stop_from_before_a_merge_settles_nothing():
    other, settled = from_elsewhere(stop(48)), stop(48, "correction", 6)
    for doubt in ({"estimated": True}, {"confirmed": False}):
        first = replace(stop(45), **doubt)
        ((status, _, price),) = judged(first, stop(46, "move", 1), other, settled)
        assert (status, price) == ("cannot_evaluate", 46)


def test_a_move_after_the_merge_follows_the_last_one_of_its_own_history():
    other = [from_elsewhere(stop(40)), from_elsewhere(stop(42, "move", 2))]
    settled = stop(44, "correction", 6)
    own = [stop(45), stop(47, "move", 1)]
    assert judged(*own, *other, settled, stop(46, "move", 7))[-1] == ("break", 47, 46)
    assert judged(stop(45), *other, settled, stop(46, "move", 7))[-1] == ("ok", 44, 46)


def test_a_move_after_a_merge_that_needed_no_correction_follows_the_stop_in_effect():
    other = [from_elsewhere(stop(45)), from_elsewhere(stop(48, "move", 2))]
    # 46 would look like a raise from 45, but the stop stood at 48
    assert judged(stop(45), *other, stop(46, "move", 7))[-1] == ("break", 48, 46)
    # typed before the two entries became one
    assert judged(stop(45), *other, stop(46, "move", 3))[-1] == ("ok", 45, 46)


def test_a_second_merge_does_not_hide_a_lowered_stop():
    """O (45, then 48) went into A (45), A was lowered to 46, then A went into another entry."""
    first = [from_elsewhere(s, "O", "A") for s in (stop(45), stop(48, "move", 2))]
    second = [from_elsewhere(s, "A", after=9) for s in (stop(45), stop(46, "move", 7))]
    assert judged(stop(45), *first, *second) == [("ok", 45, 48), ("break", 48, 46)]
    # a move on the last entry follows what came to it over both merges
    last = judged(stop(45), *first, *second, stop(44, "move", 12))[-1]
    assert last == ("break", 46, 44)
    # A moved before O came: O says nothing about it
    early = [from_elsewhere(s, "A", after=9) for s in (stop(45), stop(46, "move", 3))]
    assert judged(stop(45), *first, *early)[-1] == ("ok", 45, 46)


def set_stop(api, tranche_id, price, at=None, path="stops", **more):
    body = {"price": price, **({"at": at} if at else {}), **more}
    response = api.post(f"/api/tranches/{tranche_id}/{path}", json=body)
    assert response.status_code == 201, response.text


def tranche(api, trade_id):
    return detail(api, trade_id)["tranches"][0]["id"]


@pytest.mark.parametrize("ahead", [-2, 0, 2])
def test_merged_by_a_sync_and_then_corrected(api, ingest, db, monkeypatch, ahead):
    """Also when the clocks of the app and of the database server differ."""
    shifted = lambda: datetime.now(UTC) + timedelta(seconds=ahead)  # noqa: E731
    monkeypatch.setattr("app.journal.rebuild.now", shifted, raising=False)
    sold = trade("e2", "SELL", 10, 51, day="20240305", time="120000", order="9")
    ingest(
        report(
            statement(day="20240304", trades=[trade("e1", "BUY", 10, 50, order="1")]),
            statement(day="20240305", trades=[sold]),
            statement(day="20240307", trades=[trade("e3", "BUY", 10, 50, "20240307", order="1")]),
        )
    )
    second, first = [t["id"] for t in trades(api, symbol="AAA")]
    kept = tranche(api, first)
    set_stop(api, kept, "45", "2024-03-04T15:00:00Z")
    set_stop(api, kept, "47", "2024-03-04T16:00:00Z")
    set_stop(api, tranche(api, second), "40", "2024-03-07T15:00:00Z")
    set_stop(api, tranche(api, second), "42", "2024-03-07T16:00:00Z")
    late = trade("e4", "BUY", 5, 50, day="20240305", time="110000", order="1")
    ingest(report(statement(day="20240305", trades=[late, sold]), generated="20240401;000000"))
    (merged,) = trades(api, symbol="AAA")
    moves = lambda: [  # noqa: E731
        c["status"]
        for c in api.get("/api/rules/checks", params={"tradeId": merged["id"]}).json()["checks"]
        if c["rule"] == "stopMoved"
    ]
    assert moves() == ["cannot_evaluate", "cannot_evaluate"]
    set_stop(api, tranche(api, merged["id"]), "44", path="stop-corrections", reason="x")
    assert moves() == ["ok", "ok"]
    assert len(db.scalars(select(MergedStop)).all()) == 2


def test_stops_that_move_to_an_entry_without_any_are_its_own(api, ingest, db):
    sold = trade("e2", "SELL", 10, 51, day="20240305", time="120000", order="9")
    ingest(
        report(
            statement(day="20240304", trades=[trade("e1", "BUY", 10, 50, order="1")]),
            statement(day="20240305", trades=[sold]),
            statement(day="20240307", trades=[trade("e3", "BUY", 10, 50, "20240307", order="1")]),
        )
    )
    second = trades(api, symbol="AAA")[0]["id"]
    set_stop(api, tranche(api, second), "45", "2024-03-07T15:00:00Z")
    late = trade("e4", "BUY", 5, 50, day="20240305", time="110000", order="1")
    ingest(report(statement(day="20240305", trades=[late, sold]), generated="20240401;000000"))
    assert len(db.scalars(select(StopEvent)).all()) == 1
    assert db.scalars(select(MergedStop)).all() == []


# bans and renamed tickers (P0-009)


def ban(symbol="AAA"):
    return TickerBan(
        symbol=symbol,
        from_date=date(2024, 3, 1),
        until_date=date(2024, 4, 30),
        saved_at=datetime(2024, 2, 1, tzinfo=UTC),
        ended_at=None,
    )


def test_a_ban_covers_the_new_name_for_trades_after_the_rename():
    fills = [
        fill("buy", 1, 50, -3, symbol="ZZZ", order="o1"),
        fill("sell", 1, 50, -2, symbol="ZZZ", order="o2"),
        fill("buy", 1, 50, 3, symbol="ZZZ", order="o3"),
        fill("buy", 1, 50, 3, symbol="YYY", order="o4"),
    ]
    plain = facts(fills, bans=[ban()])
    last_old = last_moment(plain, trade_of(plain, "ZZZ", 0))
    renames = [Rename(ticker_key("AAA"), ticker_key("ZZZ"), last_old._replace(at=START))]
    found = facts(fills, bans=[ban()], renames=renames)
    status = lambda f, *which: entry.banned(f, trade_of(f, *which), 0).status  # noqa: E731
    assert status(plain, "ZZZ", 1) == "ok"
    assert status(found, "ZZZ", 1) == "break"
    assert status(found, "ZZZ", 0) == "ok"  # another company may have had the name before
    assert status(found, "YYY") == "ok"
    # renamed twice, and once back: no endless search
    chain = [
        *renames,
        Rename("ZZZ", "YYY", renames[0].after),
        Rename("YYY", "AAA", renames[0].after),
    ]
    assert status(facts(fills, bans=[ban()], renames=chain), "YYY") == "break"


def test_a_new_trade_under_the_name_the_sync_saw_change_falls_under_the_ban(api, ingest, db, ann):
    row = ban()
    row.owner_id, row.reason = ann.id, "made up"
    db.add(row)
    db.commit()
    entered = trade("e1", "BUY", 10, 50, order="1")
    closed = trade("e2", "SELL", 10, 50, day="20240305", order="2")
    days = lambda change: [  # noqa: E731
        statement(day="20240304", trades=[change(entered)]),
        statement(day="20240305", trades=[change(closed)]),
    ]
    ingest(report(*days(lambda t: t)))
    renamed = days(lambda t: t.replace('symbol="AAA"', 'symbol="ZZZ"'))
    again = trade("e3", "BUY", 10, 50, day="20240311", symbol="ZZZ", order="3")
    ingest(report(*renamed, statement(day="20240311", trades=[again]), generated="20240401;000000"))
    newest = trades(api, symbol="ZZZ")[0]
    checks = api.get("/api/rules/checks", params={"tradeId": newest["id"]}).json()["checks"]
    assert [c["status"] for c in checks if c["rule"] == "bannedTicker"] == ["break"]


def test_causes_are_the_same_after_the_same_report_again(api, ingest, db, ann):
    raw = report(
        statement(
            day="20240304",
            trades=[
                trade("e1", "BUY", 10, 50, order="1"),
                trade("e2", "BUY", 10, 51, time="110000", order="2"),
            ],
        )
    )
    ingest(raw)
    (row,) = trades(api, symbol="AAA")
    set_stop(api, tranche(api, row["id"]), "45", "2024-03-04T15:00:00Z")
    set_stop(api, tranche(api, row["id"]), "44", "2024-03-04T17:00:00Z")

    def now():
        db.expire_all()
        found, _ = evaluate.load(db, ann.id)
        return causes(found, found.trades[0])

    before = now()
    ids = [t["id"] for t in detail(api, row["id"])["tranches"]]
    assert {c for _, c in before if c.startswith("entry:")} == {f"entry:{i}" for i in ids}
    ingest(raw)
    assert now() == before
