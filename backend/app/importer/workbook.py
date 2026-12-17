"""Turns an uploaded trade log into checked rows. Nothing in the file is run or followed."""

import io
import re
import zipfile
import zlib
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from openpyxl import load_workbook

from app.journal.views import number as plain

SHEET = "Trade Log"
COLUMNS = (
    "#", "Ticker", "Setup", "Entry Date", "Entry Price", "Stop Loss", "Total Shares",
    "Final Date", "Notes", "Commission $", "Borrow Fee $", "Net P&L $",
)  # fmt: skip
MAX_BYTES = 5 * 1024 * 1024
MAX_UNPACKED = 50 * 1024 * 1024
MAX_ROWS = 5000
HEADER_WITHIN = 10
MAX_COLUMNS = 100
# read when present, to say whether an exit price is what differs
OPTIONAL = ("Avg Exit",)
PACKING = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
LIMIT = Decimal("1000000000")
GUESSED = re.compile(r"placeholder|estimat", re.IGNORECASE)


class WorkbookError(Exception):
    """Its message is shown to the user."""


@dataclass
class SheetRow:
    number: int  # the row in the sheet
    key: str  # recognises the row in a later version of the file
    ticker: str
    direction: str | None = None
    shares: Decimal | None = None
    entry_date: date | None = None
    entry_price: Decimal | None = None
    stop: Decimal | None = None
    estimated: bool = False
    setup: str = ""
    note: str = ""
    open: bool = False
    commission: Decimal = Decimal(0)
    borrow: Decimal = Decimal(0)
    net: Decimal | None = None
    exit_price: Decimal | None = None
    problem: str | None = None
    # when the row's trade ended: the month the workbook counts it in (D10a-1)
    final_date: date | None = None
    final_unreadable: bool = False  # a final date is there but is not a date


def _number(value, what, required=False):
    if value is None or value == "":
        if required:
            raise ValueError(f"no {what}")
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"the {what} is not a number")
    found = Decimal(repr(value))
    if not (found.is_finite() and -LIMIT <= found <= LIMIT):
        raise ValueError(f"the {what} is out of range")
    return found.quantize(Decimal("0.00000001"))


def _text(value, limit):
    return str(value or "").replace("\x00", "").strip()[:limit]


def _read(number, values):
    ticker = _text(values["Ticker"], 100).upper()
    row = SheetRow(number=number, key="", ticker=ticker[:20])
    row.setup = _text(values["Setup"], 200)
    row.note = _text(values["Notes"], 5000)
    try:
        if not re.fullmatch(r"[A-Z0-9. ]{1,20}", ticker):
            raise ValueError("unusable ticker")
        shares = _number(values["Total Shares"], "shares", required=True)
        if not shares:
            raise ValueError("the shares are zero")
        row.shares, row.direction = abs(shares), "long" if shares > 0 else "short"
        entered = values["Entry Date"]
        if not isinstance(entered, date) or not 1990 <= entered.year <= 2100:
            raise ValueError("the entry date is not a date")
        row.entry_date = entered.date() if isinstance(entered, datetime) else entered
        row.entry_price = _number(values["Entry Price"], "entry price", required=True)
        row.stop = _number(values["Stop Loss"], "stop")
        if row.entry_price <= 0 or (row.stop is not None and row.stop <= 0):
            raise ValueError("a price is not above zero")
        row.net = _number(values["Net P&L $"], "net result")
        row.commission = _number(values["Commission $"], "commission") or Decimal(0)
        row.borrow = _number(values["Borrow Fee $"], "borrow fee") or Decimal(0)
        row.estimated = row.stop is not None and bool(GUESSED.search(row.note))
        final = values["Final Date"]
        row.open = final in (None, "")
        if isinstance(final, date) and 1990 <= final.year <= 2100:
            row.final_date = final.date() if isinstance(final, datetime) else final
        elif not row.open:
            row.final_unreadable = True
        leaving = values.get("Avg Exit")
        if isinstance(leaving, int | float):
            row.exit_price = _number(leaving, "exit price")
    except ValueError as problem:
        row.problem = str(problem)
    return row


def _key(row):
    parts = (
        row.ticker,
        row.direction,
        row.entry_date,
        row.shares and plain(row.shares),
        row.entry_price and plain(row.entry_price),
    )
    return (
        "|".join(str(p) for p in parts) if row.problem is None else f"row {row.number}|{row.ticker}"
    )


def _rows(sheet):
    columns, found = None, []
    for number, cells in enumerate(sheet.iter_rows(max_col=MAX_COLUMNS, values_only=True), 1):
        if columns is None:
            names = {str(c).strip(): i for i, c in enumerate(cells) if c is not None}
            if "Ticker" in names:
                missing = [c for c in COLUMNS if c not in names]
                if missing:
                    raise WorkbookError(f"The column “{missing[0]}” is missing.")
                columns = names
            elif number >= HEADER_WITHIN:
                break
            continue
        values = {name: cells[columns[name]] for name in (*COLUMNS, *OPTIONAL) if name in columns}
        if values["Ticker"] not in (None, ""):
            found.append(_read(number, values))
        if len(found) > MAX_ROWS or number > MAX_ROWS * 2:
            raise WorkbookError(f"The sheet has more than {MAX_ROWS} rows.")
    if columns is None:
        raise WorkbookError("The header row with “Ticker” was not found.")
    return found


def parse(content):
    if len(content) > MAX_BYTES:
        raise WorkbookError("The file is larger than 5 MB.")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            items = archive.infolist()
    except Exception:
        raise WorkbookError("This is not an Excel (.xlsx) file.") from None
    # other packings can hide how large the content really is
    if any(i.compress_type not in PACKING for i in items):
        raise WorkbookError("This is not an Excel (.xlsx) file.")
    if sum(i.file_size for i in items) > MAX_UNPACKED:
        raise WorkbookError("The file is too large once unpacked.")
    try:
        honest = all(_size(content, i) == i.file_size for i in items)
    except zlib.error:
        honest = False
    if not honest:
        raise WorkbookError("The Excel file could not be read.")
    try:
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
        if SHEET not in book.sheetnames:
            raise WorkbookError(f"The sheet “{SHEET}” is missing.")
        sheet = book[SHEET]
        # the size a file declares for its sheet can be smaller than what it holds
        sheet.reset_dimensions()
        rows = _rows(sheet)
    except WorkbookError:
        raise
    except Exception:
        # a damaged file fails in many ways, and the details say nothing useful
        raise WorkbookError("The Excel file could not be read.") from None
    for row in rows:
        row.key = _key(row)
    return rows


def _size(content, item):
    """How large a part really is once unpacked, without holding it in memory.

    A file can claim less than it holds, and the library that reads it would unpack it all.
    """
    header = content[item.header_offset : item.header_offset + 30]
    start = item.header_offset + 30
    start += int.from_bytes(header[26:28], "little") + int.from_bytes(header[28:30], "little")
    packed = content[start : start + item.compress_size]
    if item.compress_type == zipfile.ZIP_STORED:
        return len(packed)
    unpacker, total = zlib.decompressobj(-15), 0
    while packed and total <= MAX_UNPACKED:
        total += len(unpacker.decompress(packed, 1024 * 1024))
        packed = unpacker.unconsumed_tail
    return total
