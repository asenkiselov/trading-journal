"""Made-up workbooks with the same layout as the trade log. No real data."""

import io
from datetime import datetime

from openpyxl import Workbook

HEADERS = [
    "#", "Ticker", "Setup", "Entry Date", "Entry Price", "Stop Loss", "Total Shares",
    "Final Date", "Notes", "Commission $", "Borrow Fee $", "Net P&L $",
]  # fmt: skip


def row(ticker="AAA", shares=10, day=4, price=50, stop=45, **more):
    values = {
        "#": 1,
        "Ticker": ticker,
        "Setup": "breakout",
        "Entry Date": datetime(2024, 3, day),
        "Entry Price": price,
        "Stop Loss": stop,
        "Total Shares": shares,
        "Final Date": datetime(2024, 3, day + 2),
        "Notes": "made-up note",
        "Commission $": 2,
        "Borrow Fee $": 0,
        "Net P&L $": 98,
    }
    return values | {HEADER_OF[k]: v for k, v in more.items()}


HEADER_OF = {
    "number": "#",
    "setup": "Setup",
    "note": "Notes",
    "final": "Final Date",
    "net": "Net P&L $",
    "commission": "Commission $",
    "borrow": "Borrow Fee $",
    "date": "Entry Date",
}


def workbook(rows, headers=HEADERS, sheet="Trade Log"):
    book = Workbook()
    book.active.title = "Instructions"
    page = book.create_sheet(sheet)
    page.append(["TRADE LOG"])
    page.append(["explanation"])
    page.append(list(headers))
    for values in rows:
        page.append([values.get(h) for h in headers])
    page.append([None] * len(headers))
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
