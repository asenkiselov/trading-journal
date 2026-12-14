"""Made-up trades and settings for the checks. No figure here is anyone's own limit."""

import uuid
from datetime import date, timedelta

from app.journal.grouping import group
from app.journal.results import evaluate
from app.rules.facts import Facts, StopFact, TradeFacts
from app.rules.limits import BLANK, LimitHistory, Saved
from tests.journal.factories import START, D, fill

ACCOUNT = ("test", "A1")
MONDAY = date(2024, 3, 4)  # the US Eastern day of START

__all__ = ["START", "D", "fill"]


def tier(**limits):
    return BLANK.model_copy(update={k: D(v) if "." in v else int(v) for k, v in limits.items()})


def stop(price, kind="original", at=0, entered=None, confirmed=True, estimated=False):
    """`at` and `entered` are in days after START."""
    return StopFact(
        kind=kind,
        price=D(price),
        effective_at=START + timedelta(days=at),
        entered_at=START + timedelta(days=at if entered is None else entered),
        confirmed=confirmed,
        estimated=estimated,
        id=uuid.uuid4(),
    )


def facts(fills, stops=None, *, value="10000", disputed=(), no_plan=(), trade_fees=(), **more):
    """Facts with one account value every day. `stops` maps an order reference to its stops."""
    trades = [
        TradeFacts(
            id=t.opening_fill_id,
            trade=t,
            before_borrow=evaluate(t, {}).net,
            borrow=[(day, D(a)) for symbol, day, a in trade_fees if symbol == t.symbol],
            stops={x.key: (stops or {}).get(x.key, []) for x in t.tranches},
            disputed=frozenset(disputed),
            has_setup=t.symbol not in no_plan,
            no_plan=t.symbol in no_plan,
        )
        for t in group(fills)[0]
    ]
    days = [MONDAY + timedelta(days=n) for n in range(-40, 60)]
    given = {
        "values": {} if value is None else {ACCOUNT: {d: D(value) for d in days}},
        "borrow": {},
        "sectors": {},
        "limits": LimitHistory([Saved(START - timedelta(days=90), BLANK)]),
        "bans": [],
        "synced_at": None,
    }
    return Facts(trades=trades, fills={f.id: f for f in fills}, **(given | more))


def trade_of(found, symbol="AAA", number=-1):
    return [t for t in found.trades if t.trade.symbol == symbol][number]


def last_moment(found, mine, tranche=-1):
    return found.moments(mine.trade.tranches[tranche])[-1]
