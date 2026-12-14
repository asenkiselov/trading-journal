"""CAP-P0-007, 010, 012: the account as the broker sees it, and the difference."""

from datetime import date

from tests.sync.fixtures import borrow, cash, position, rate, statement, trade, value

ONE, TWO = "20240304", "20240305"


def account(api):
    (found,) = api.get("/api/account").json()["accounts"]
    return found


def month(second="1054", mark="56", **extra):
    first = statement(
        day=ONE,
        cash=[cash("c1", "Deposits/Withdrawals", "1000", day=ONE)],
        trades=[trade("e1", "BUY", 10, 50, day=ONE)],
        positions=[position("AAA", "10", day=ONE, mark="55")],
        values=[value("1049", day=ONE, dividendAccruals="0", interestAccruals="0")],
        rates=[rate(to_usd="1.25", day=ONE)],
    )
    then = statement(
        day=TWO,
        positions=[position("AAA", "10", day=TWO, mark=mark)],
        values=[value(second, day=TWO, dividendAccruals="5", interestAccruals="-1")],
        rates=[rate(to_usd="1.25", day=TWO)],
        **extra,
    )
    return first, then


def test_figures_carry_their_date_and_match_the_broker(api, synced):
    synced(*month(second="1063"))
    found = account(api)
    assert (found["asOf"], found["value"], found["valueEur"]) == ("2024-03-05", "1063.00", "850.40")
    assert (found["realized"], found["appValue"], found["difference"]) == (
        "999.00",
        "1063.00",
        "0.00",
    )
    assert (found["matches"], found["netPutIn"], found["result"]) == (True, "1000.00", "63.00")
    assert found["initialCapital"] == {"date": "2024-03-04", "amount": "1000.00"}
    assert found["return"] == "0.063" and not found["approximate"]


def test_a_difference_above_a_dollar_warns_with_every_part(api, synced):
    synced(*month(second="1040"))
    found = account(api)
    assert (found["matches"], found["difference"]) == (False, "23.00")
    assert found["components"] == {
        "realized": "999.00",
        "unrealized": "60.00",
        "dividendAccrual": "5.00",
        "interestAccrual": "-1.00",
        "revaluation": "0.00",
    }


def test_a_dollar_or_less_is_no_warning(api, synced):
    synced(*month(second="1062"))
    assert (account(api)["difference"], account(api)["matches"]) == ("1.00", True)


def test_borrow_fees_the_broker_has_not_charged_are_named(api, synced):
    first, then = month(second="1063", borrow=[borrow("BBB", "-4", day=TWO)])
    synced(first, then)
    found = account(api)
    assert found["borrow"] == {"fees": "4.00", "charged": "0.00"}
    assert any("not charged yet" in p for p in found["problems"])


def test_a_missing_price_is_said_and_nothing_is_invented(api, synced):
    first, _ = month()
    then = statement(day=TWO, values=[value("1063", day=TWO)])
    synced(first, then)
    found = account(api)
    assert (found["appValue"], found["difference"], found["matches"]) == (None, None, None)
    assert found["value"] == "1063.00"
    assert any("AAA" in p for p in found["problems"])


def test_an_account_value_in_another_currency_is_not_read_as_dollars(api, synced):
    synced(statement(day=ONE, values=[value("100", day=ONE, currency="EUR")]))
    found = account(api)
    assert (found["value"], found["return"]) == (None, None)
    assert any("EUR" in p for p in found["problems"])


def test_history_gives_every_day(api, synced):
    synced(*month(second="1063"))
    found = api.get("/api/account/history", params={"broker": "ibkr", "account": "U0000001"}).json()
    assert [(d["date"], d["value"], d["flow"], d["difference"]) for d in found["days"]] == [
        ("2024-03-04", "1049.00", "1000.00", "0.00"),
        ("2024-03-05", "1063.00", "0.00", "0.00"),
    ]


def test_an_account_with_only_items_added_by_hand(api, add):
    add(amount="500")
    found = account(api)
    assert (found["value"], found["realized"], found["netPutIn"]) == (None, "500.00", "500.00")
    assert found["asOf"] == date.today().isoformat() or found["asOf"] < date.today().isoformat()


def arrival(dated, reported, amount="1000", ref="c1"):
    """A deposit the broker dates one day and adds to the account value on another."""
    return cash(ref, "Deposits/Withdrawals", amount, day=dated, reported=reported)


def plain(day, total, *items):
    return statement(day=day, cash=list(items), values=[value(total, day=day)])


def test_a_deposit_counts_on_the_day_it_reaches_the_account_value(api, synced):
    synced(
        plain("20240304", "0"),
        plain("20240305", "1000", arrival("20240304", "20240305")),
        plain("20240306", "1100"),
    )
    found = account(api)
    assert (found["return"], found["approximate"]) == ("0.1", False)


def test_a_later_deposit_dated_early_does_not_bend_the_return(api, synced):
    synced(
        plain("20240304", "1000", arrival("20240304", "20240304")),
        plain("20240305", "1000"),
        plain("20240306", "6000", arrival("20240305", "20240306", "5000", "c2")),
    )
    assert account(api)["return"] == "0"


def test_money_already_there_before_the_history_is_not_called_profit(api, synced):
    synced(plain("20240304", "50100", arrival("20240304", "20240304", "100")))
    found = account(api)
    assert (found["result"], found["approximate"]) == (None, True)
    assert any("already" in p for p in found["problems"])


def test_a_deposit_typed_days_earlier_is_still_asked_about(api, add, synced):
    add(day="2024-03-04", amount="1000")
    synced(plain("20240307", "1000", arrival("20240307", "20240307")))
    assert len(api.get("/api/account").json()["questions"]) == 1


def test_editing_after_same_asks_again(api, add, synced):
    add(amount="1000", day="2024-03-04")
    synced(plain("20240304", "1000", arrival("20240304", "20240304")))
    (question,) = api.get("/api/account").json()["questions"]
    body = {"reference": question["reference"], "same": True}
    api.post(f"/api/account/cash/{question['manualId']}/match", json=body)
    edit = {"broker": "ibkr", "account": "U0000001", "kind": "deposit", "day": "2024-03-04"}
    path = f"/api/account/cash/{question['manualId']}"
    changed = api.put(path, json=edit | {"amount": "999"}).json()
    assert changed["questions"] == []  # no longer alike, so nothing to ask
    again = api.put(path, json=edit | {"amount": "1000"}).json()
    assert len(again["questions"]) == 1
    assert api.post(f"{path}/match", json=body).status_code == 200


def test_a_corrected_synced_item_asks_again(api, add, synced):
    add(amount="1000", day="2024-03-04")
    synced(plain("20240304", "1000", arrival("20240304", "20240304")))
    (question,) = api.get("/api/account").json()["questions"]
    body = {"reference": question["reference"], "same": True}
    api.post(f"/api/account/cash/{question['manualId']}/match", json=body)
    synced(plain("20240304", "1000", arrival("20240301", "20240304", "500")))
    after = api.get("/api/account").json()
    assert after["questions"] == []
    assert [i["counted"] for i in after["items"]] == [True, True]


def test_each_item_shows_its_amount_in_dollars_and_those_without_a_rate_are_named(api, add):
    add(kind="dividend", amount="5", currency="GBP")
    add(amount="7")
    shown = api.get("/api/account").json()
    assert sorted(str(i["usd"]) for i in shown["items"]) == ["7.00", "None"]
    assert any("5 GBP on 2024-03-04" in p for p in shown["accounts"][0]["problems"])


def test_an_execution_typed_and_synced_is_pointed_out(api, synced):
    body = {
        "broker": "ibkr", "account": "U0000001", "symbol": "AAA", "side": "buy",
        "quantity": "10", "price": "50", "executedAt": "2024-03-04T15:00:00Z",
    }  # fmt: skip
    assert api.post("/api/fills", json=body).status_code == 201
    synced(*month())
    assert any("entered twice" in p for p in account(api)["problems"])


def test_a_smaller_earlier_balance_is_not_called_profit_either(api, synced):
    synced(plain("20240304", "40000", arrival("20240304", "20240304", "30000")))
    found = account(api)
    assert (found["result"], found["initialCapital"], found["return"]) == (None, None, "0")
    assert any("already" in p for p in found["problems"])


def test_a_typed_deposit_the_broker_has_not_confirmed_is_said(api, add, synced):
    synced(plain("20240304", "10000", arrival("20240304", "20240304", "10000")))
    assert account(api)["approximate"] is False
    add(amount="700", day="2024-03-04")
    found = account(api)
    assert found["approximate"] is True
    assert any("not confirmed by IBKR" in p for p in found["problems"])


def test_a_restated_item_said_to_be_the_same_is_named(api, add, synced):
    add(amount="1000", day="2024-03-04")
    synced(plain("20240304", "1000", arrival("20240304", "20240304")))
    (question,) = api.get("/api/account").json()["questions"]
    body = {"reference": question["reference"], "same": True}
    api.post(f"/api/account/cash/{question['manualId']}/match", json=body)
    synced(plain("20240304", "1001", arrival("20240304", "20240304", "1001")))
    assert any("changed an item" in p for p in account(api)["problems"])
