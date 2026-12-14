"""SYNC-P0-014, 016: which entry or add a workbook row belongs to."""

from datetime import date
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from app.importer.match import Entry, Row, match


def entry(ref="e1", trade="t1", quantity=10, price=50, day=4, symbol="AAA", direction="long"):
    return Entry(
        ref, trade, symbol, direction, date(2024, 3, day), Decimal(quantity), Decimal(price)
    )


def wanted(key="r1", shares=10, price=50, day=4, ticker="AAA", direction="long", **more):
    return Row(key, ticker, direction, date(2024, 3, day), Decimal(shares), Decimal(price), **more)


def outcome(rows, entries):
    return {k: (m.status, m.entries) for k, m in match(rows, entries).items()}


def test_exact_and_unique_is_matched():
    assert outcome([wanted()], [entry(), entry("e2", "t2", symbol="BBB")]) == {
        "r1": ("matched", ["e1"])
    }


def test_near_misses_are_only_suggested():
    for row in (wanted(day=5), wanted(shares=11)):
        found = match([row], [entry()])["r1"]
        assert (found.status, found.entries, found.suggestions) == ("unmatched", [], ["e1"])
    assert match([wanted(day=8)], [entry()])["r1"].suggestions == []
    assert match([wanted(direction="short")], [entry()])["r1"].suggestions == []


def test_price_breaks_a_tie_and_a_true_tie_is_left_to_the_user():
    entries = [entry("e1", price=50), entry("e2", "t2", price=60)]
    assert outcome([wanted(price=59)], entries)["r1"] == ("matched", ["e2"])
    assert outcome([wanted(price=55)], entries)["r1"][0] == "unmatched"
    rows = [wanted("r1", price=50), wanted("r2", price=60)]
    assert outcome(rows, entries) == {"r1": ("matched", ["e1"]), "r2": ("matched", ["e2"])}
    same = [wanted("r1"), wanted("r2")]
    assert {s for s, _ in outcome(same, [entry(), entry("e2", "t2")]).values()} == {"unmatched"}


def test_one_entry_takes_one_row():
    found = outcome([wanted("r1"), wanted("r2")], [entry()])
    assert [s for s, _ in found.values()] == ["unmatched", "unmatched"]


def test_shares_bought_in_two_orders_of_one_trade_on_one_day():
    entries = [entry("e1", quantity=4), entry("e2", quantity=6)]
    assert outcome([wanted()], entries)["r1"] == ("matched", ["e1", "e2"])
    other_trade = [entry("e1", quantity=4), entry("e2", "t2", quantity=6)]
    assert outcome([wanted()], other_trade)["r1"][0] == "unmatched"


def test_the_users_links_and_skips_come_first():
    rows = [
        wanted("r1", decision="link", links=("e2",)),
        wanted("r2"),
        wanted("r3", decision="skip"),
        wanted("r4", problem="no shares"),
    ]
    found = outcome(rows, [entry("e2"), entry("e1", "t2")])
    assert found["r1"] == ("matched", ["e2"]) and found["r2"] == ("matched", ["e1"])
    assert (found["r3"][0], found["r4"][0]) == ("skipped", "unreadable")


def test_a_link_to_an_entry_that_is_gone_is_unmatched():
    row = wanted(decision="link", links=("gone",))
    assert outcome([row], [entry()])["r1"][0] == "unmatched"


numbers = st.integers(1, 3)


@given(
    st.lists(st.tuples(numbers, numbers, numbers), max_size=6),
    st.lists(st.tuples(numbers, numbers, numbers), max_size=6),
    st.randoms(),
)
def test_every_row_ends_one_way_whatever_the_order(row_values, entry_values, shuffle):
    rows = [wanted(f"r{i}", shares=a, price=b, day=c) for i, (a, b, c) in enumerate(row_values)]
    entries = [
        entry(f"e{i}", f"t{i % 3}", quantity=a, price=b, day=c)
        for i, (a, b, c) in enumerate(entry_values)
    ]
    first = outcome(rows, entries)
    assert set(first) == {r.key for r in rows}
    used = [ref for status, refs in first.values() if status == "matched" for ref in refs]
    assert len(used) == len(set(used))
    shuffle.shuffle(rows)
    shuffle.shuffle(entries)
    assert outcome(rows, entries) == first


def test_an_entry_taken_by_one_row_is_not_part_of_anothers_sum():
    entries = [entry("e1", quantity=4), entry("e2", quantity=6)]
    found = outcome([wanted("r1", shares=10), wanted("r2", shares=6)], entries)
    assert found == {"r1": ("unmatched", []), "r2": ("matched", ["e2"])}
