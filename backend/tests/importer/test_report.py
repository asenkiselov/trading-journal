"""SYNC-P0-017: nothing is left out of the report, and no reason is made up."""

from .factories import row


def test_a_row_without_a_net_result_is_still_listed(api, trade, upload):
    trade()
    trade(side="sell", price="60", day=6)
    report = upload([row(net=None)])["report"]
    (found,) = report["trades"]
    assert (found["workbook"], found["difference"]) == (None, None)
    assert found["reasons"] == ["the workbook has no net result"]


def test_every_entry_without_a_row_is_listed_also_before_the_first_row(api, trade, upload):
    trade("EARLY", day=1)
    trade()
    listed = upload([row()])["report"]["withoutRow"]
    assert [e["symbol"] for e in listed] == ["EARLY"]


def test_more_shares_than_the_rows_is_said(api, trade, upload):
    trade()
    trade(quantity="5", day=5)
    trade(side="sell", quantity="15", price="60", day=7)
    (found,) = upload([row(net=98)])["report"]["trades"]
    assert "shares differ: app 15, workbook 10" in found["reasons"]


def test_what_a_price_does_not_explain_is_still_said(api, trade, upload):
    trade()
    trade(side="sell", price="60", day=6)
    (found,) = upload([row(price=50.2, net=-500)])["report"]["trades"]
    assert found["reasons"] == [
        "entry price differs: app 50, workbook 50.2",
        "unexplained: the result before costs differs by 596.00",
    ]


def test_missing_figures_are_counted(api, trade, upload):
    trade()
    trade(side="sell", price="60", day=6)
    report = upload([row(net=None, stop=None)])["report"]
    assert (report["withoutNet"], report["rowsWithoutStop"]) == (1, [4])
