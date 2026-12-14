"""The figures of one account as the screen shows them, each with what stands in its way."""

from app.journal.views import money, number
from app.ledger.balance import ZERO
from app.ledger.history import TOLERANCE, in_euros


def _problems(account, latest, mine, difference, point):
    said = []
    others = sorted({v.currency for v in account.values} - {"USD"})
    if others:
        said.append(f"The account value is in {others[0]}, which is not supported yet.")
    if mine.initial is None:
        said.append("No deposit was found, so there is no starting capital.")
    if mine.held_out:
        named = "; ".join(
            f"{i.kind} {number(i.amount)} {i.currency} on {i.day}" for i in mine.held_out[:5]
        )
        more = len(mine.held_out) - 5
        said.append(
            f"Cash items without an exchange rate, not counted: {named}"
            + (f"; and {more} more." if more > 0 else ".")
        )
    if account.unconfirmed() and not account.questions:
        said.append(
            "Deposits or withdrawals typed by you and not confirmed by IBKR: "
            f"{len(account.unconfirmed())}. If IBKR books one on another day, or not at all, the "
            "return and result are wrong."
        )
    if account.restated:
        said.append(
            "IBKR changed an item you said was the same as one you typed; both are counted now."
        )
    if account.duplicates:
        said.append(
            f"Executions that look entered twice: {account.duplicates}. See the Sync screen."
        )
    if point and point.held_before:
        said.append(
            "The account already held money when the history starts, so the result cannot be "
            "worked out and the return counts from the first day."
        )
    if point and point.broken:
        said.append(
            f"The return cannot be worked out: on {point.broken} the money moved and the account "
            "value do not fit together."
        )
    if mine.no_mark:
        said.append(
            f"No price for {', '.join(mine.no_mark)} on {mine.day}; the value cannot be checked."
        )
    if latest and (latest.dividend_accrual is None or latest.interest_accrual is None):
        said.append("The report gives no accrued dividends and interest; they are left out.")
    if mine.unscored:
        said.append(
            f"Executions of other instruments or currencies, not in these figures: {mine.unscored}."
        )
    if account.questions:
        said.append(f"Possible duplicates not answered, both counted: {account.questions}.")
    if any(i.arrived > mine.day for i in account.book.items):
        said.append(f"Cash items dated after {mine.day} are not counted yet.")
    waiting = mine.borrow_fees - mine.borrow_charged
    if difference is not None and waiting > TOLERANCE and abs(difference + waiting) <= TOLERANCE:
        said.append(
            f"The difference equals the borrow fees not charged yet, {money(waiting)}. IBKR's "
            "accrued interest may already include them; if so they are counted twice here."
        )
    return said


def figures(account, today):
    points = account.points()
    latest = max(account.dollars(), key=lambda v: v.day, default=None)
    as_of = latest.day if latest else today
    mine = account.on(as_of, latest)
    value = latest.total if latest else None
    difference = None if value is None or mine.value is None else mine.value - value
    put_in = sum((a for d, a in account.flows() if d <= as_of), ZERO)
    point = points[-1] if points else None
    return {
        "broker": account.broker,
        "account": account.account,
        "asOf": as_of.isoformat(),
        "value": money(value),
        "valueEur": money(in_euros(account, value, as_of)),
        "realized": money(mine.realized),
        "appValue": money(mine.value),
        "initialCapital": None
        if not mine.initial or (point and point.held_before)
        else {"date": mine.initial[0].isoformat(), "amount": money(mine.initial[1])},
        "netPutIn": money(put_in),
        "result": None if value is None or (point and point.held_before) else money(value - put_in),
        "return": number(point.total, 6) if point else None,
        "approximate": bool(point and (point.approximate or account.unconfirmed())),
        "difference": money(difference),
        # within a dollar is taken as the same (CAP-P0-010)
        "matches": None if difference is None else abs(difference) <= TOLERANCE,
        "components": {
            "realized": money(mine.realized),
            "unrealized": money(mine.unrealized),
            "dividendAccrual": money(mine.dividend_accrual),
            "interestAccrual": money(mine.interest_accrual),
            "revaluation": money(mine.revaluation),
        },
        "borrow": {"fees": money(mine.borrow_fees), "charged": money(mine.borrow_charged)},
        "problems": _problems(account, latest, mine, difference, point),
    }


def day_by_day(account):
    return [
        {
            "date": point.day.isoformat(),
            "value": money(point.value),
            "flow": money(point.flow),
            "return": number(point.total, 6),
            "approximate": point.approximate,
            "difference": money(difference),
        }
        for point, _, difference in account.days()
    ]
