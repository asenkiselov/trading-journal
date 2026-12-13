"""A made-up broker for the development copy and tests: no network, no token."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal

from app.sync import connector as c

DAY = date(2024, 3, 4)
ACCOUNT = "DEMO"


class FakeConnector:
    broker = "ibkr"
    needs_token = False

    def download(self, token, query_id, date_from, date_to):
        return json.dumps({"day": DAY.isoformat()}).encode()

    def parse(self, raw):
        day = date.fromisoformat(json.loads(raw)["day"])
        moment = datetime(day.year, day.month, day.day, 15, tzinfo=UTC)
        fills = [
            c.ReportFill(
                account=ACCOUNT,
                execution_ref=f"demo-{number}",
                order_ref=f"demo-order-{number}",
                symbol=symbol,
                instrument_type="STK",
                side=side,
                quantity=Decimal(10),
                price=Decimal(price),
                commission=Decimal(1),
                currency="USD",
                executed_at=moment,
                report_day=day,
            )
            for number, (symbol, side, price) in enumerate(
                [("DEMOA", "buy", "20"), ("DEMOB", "sell", "30")], start=1
            )
        ]
        return c.Report(
            accounts=[ACCOUNT],
            period_from=day,
            period_to=day,
            generated_at=moment,
            fills=fills,
            positions=[
                c.Position(ACCOUNT, day, "DEMOA", Decimal(10), Decimal(21)),
                c.Position(ACCOUNT, day, "DEMOB", Decimal(-10), Decimal(29)),
            ],
            values=[
                c.AccountValue(ACCOUNT, day, Decimal(10000), Decimal(10090), Decimal(-90), "USD")
            ],
        )
