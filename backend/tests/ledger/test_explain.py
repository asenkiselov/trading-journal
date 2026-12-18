"""Phase 10db Task 6: explaining a difference from IBKR (CAP-P1-002; D10db-6). Made-up figures."""

from datetime import date
from decimal import Decimal as D

from app.ledger.explain import Candidate, explain


def on(day):
    return date(2024, 3, day)


def days(*differences):
    return [(on(i + 1), None if d is None else D(d)) for i, d in enumerate(differences)]


def candidate(day, amount, kind="dividend", text="made-up"):  # amount: effect on the balance
    return Candidate(on(day), kind, D(amount), text)


def test_the_first_day_of_the_latest_run_and_the_closest_items_first():
    found = explain(
        days("0", "0.4", "-12.74", "-12.34", "-12.34"),
        [
            candidate(3, "-50"),
            candidate(3, "-13.10", text="close"),
            candidate(9, "-13", text="far"),
        ],
    )
    assert found.since == on(3)
    assert found.change == D("-13.14")  # from 0.40 the day before to -12.74
    assert found.summary == (
        "Since 2024-03-03 the app is 12.34 USD below IBKR; that day it moved by 13.14. "
        "IBKR may have income the app does not (a dividend, interest, a deposit), "
        "or the app a cost IBKR does not."
    )
    # the far one (6 days off) is left out; within 1.00 of the move comes first
    assert [c.text for c in found.suggestions] == ["close", "made-up"]
    assert found.suggestions[0].close


def test_a_difference_that_came_and_went_does_not_move_the_day():
    found = explain(days("5", "5", "0", "3", "3"), [])
    assert found.since == on(4) and found.change == D(3)
    assert "above IBKR" in found.summary


def test_within_a_dollar_everywhere_there_is_nothing_to_explain():
    assert explain(days("0.5", "-1.00", "1"), [candidate(2, "1")]) is None
    assert explain(days("5", None), []) is None  # the latest day cannot be compared


ACCOUNT = {"broker": "ibkr", "account": "U0000001"}


def test_an_item_added_by_hand_that_ibkr_does_not_have(api, other_api, synced, add):
    from tests.ledger.test_history import month

    synced(*month(second="1063"))
    add(kind="deposit", amount="30", day="2024-03-05", note="made-up")
    found = api.get("/api/account/explain", params=ACCOUNT)
    assert found.status_code == 200, found.text
    shown = found.json()
    assert shown["since"] == "2024-03-05"
    assert shown["change"] == "30.00"
    assert "above IBKR" in shown["summary"]
    first = shown["suggestions"][0]
    assert first == {
        "date": "2024-03-05",
        "kind": "deposit",
        "amount": "30.00",
        "text": "deposit of 30 USD, added by hand",
        "close": True,
    }
    assert shown["notCounted"] == [] and shown["skipped"] == []
    assert other_api.get("/api/account/explain", params=ACCOUNT).status_code == 404


def test_explaining_writes_nothing(api, synced, add, db):
    from sqlalchemy import func, select

    from app.ledger.models import CashMatch, ManualCash
    from app.sync.models import CashRow, SyncRun
    from tests.ledger.test_history import month

    synced(*month(second="1063"))
    add(kind="deposit", amount="30", day="2024-03-05", note="made-up")
    tables = (CashRow, ManualCash, CashMatch, SyncRun)
    count = lambda: [db.scalar(select(func.count()).select_from(t)) for t in tables]  # noqa: E731
    before = count()
    assert api.get("/api/account/explain", params=ACCOUNT).status_code == 200
    db.expire_all()
    assert count() == before


def test_nothing_to_explain(api, synced):
    from tests.ledger.test_history import month

    synced(*month(second="1063"))
    assert api.get("/api/account/explain", params=ACCOUNT).json() == {
        "since": None, "change": None, "summary": None, "suggestions": [], "notCounted": [],
        "skipped": [],
    }  # fmt: skip


def test_a_same_size_amount_the_wrong_way_is_not_close():
    # the app went 30 above IBKR: something it counts that adds 30, not a cost of 30
    found = explain(
        days("0", "30", "30"),
        [candidate(2, "-30", kind="commission", text="cost"), candidate(2, "30", text="adds")],
    )
    assert [(c.text, c.close) for c in found.suggestions] == [("adds", True), ("cost", False)]


def test_an_unknown_day_before_gives_no_move():
    found = explain(days("5", None, "3", "3"), [candidate(3, "3", text="same")])
    assert found.since == on(3) and found.change is None
    assert "moved" not in found.summary
    # set beside the difference itself
    assert found.suggestions[0].close


def test_a_run_from_the_first_day_moves_from_nothing():
    found = explain(days("4", "4"), [candidate(1, "4", text="same")])
    assert found.since == on(1) and found.change == D(4)
    assert "moved by 4.00" in found.summary and found.suggestions[0].close


def test_commissions_the_balance_counts_with_their_sign(api, synced, add):
    from tests.ledger.test_history import month
    from tests.sync.fixtures import trade

    # an option's commission is not counted by the balance: it is not offered either
    option = trade("e9", "BUY", 1, 2, day="20240305", category="OPT", commission="-7")
    synced(*month(second="1063", trades=[option]))
    add(kind="deposit", amount="30", day="2024-03-05", note="made-up")
    found = explain_of(api)
    assert found["since"] == "2024-03-05"
    shown = [(s["kind"], s["amount"]) for s in found["suggestions"]]
    assert ("commission", "-1.00") in shown  # the stock buy of the 4th, a cost
    assert ("commission", "-7.00") not in shown


def explain_of(api):
    return api.get("/api/account/explain", params=ACCOUNT).json()
