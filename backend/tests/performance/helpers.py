"""Trade results built by hand. All figures are made up."""

from decimal import Decimal as D

from app.journal.results import TradeResult, TrancheResult, cents


def made(net, r=None, hold=3, is_open=False, needs_review=False, estimated=False):
    """A result as the journal makes one: net to the cent decides win, loss or break-even."""
    net = D(str(net))
    shown = cents([net])[0]
    result = "open" if is_open else "win" if shown > 0 else "loss" if shown < 0 else "be"
    part = TrancheResult(
        key="t1", quantity=D(10), open_quantity=D(0), avg_entry=D(50), gross=net, fees=D(0),
        net=net, original_stop=D(48), current_stop=D(48), stop_confirmed=not needs_review,
        estimated=estimated, risk=D(20), error=None, net_cents=shown,
    )  # fmt: skip
    return TradeResult(
        quantity=D(10), open_quantity=D(10) if is_open else D(0), avg_entry=D(50),
        avg_exit=None if is_open else D(51), cost=D(500), gross=net, fees=D(0), net=net,
        net_cents=shown, risk=D(20), r=None if r is None else D(str(r)), pnl_percent=D(0),
        result=result, hold_days=None if is_open else hold, needs_review=needs_review,
        error=None, tranches=[part],
    )  # fmt: skip


def typed(api, symbol, side, price, day, quantity="10", commission="0"):
    body = {
        "broker": "test", "account": "A1", "symbol": symbol, "side": side, "quantity": quantity,
        "price": price, "commission": commission, "executedAt": f"2024-03-{day:02}T15:00:00Z",
    }  # fmt: skip
    response = api.post("/api/fills", json=body)
    assert response.status_code == 201, response.text


def round_trip(api, symbol, entry, exit_price, day):
    typed(api, symbol, "buy", entry, day)
    typed(api, symbol, "sell", exit_price, day + 1)
