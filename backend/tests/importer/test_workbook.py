"""SYNC-P0-014: reading the trade log, and refusing what cannot be read safely."""

import io
import re
import zipfile
from datetime import date
from decimal import Decimal

import pytest

from app.importer import workbook as reader
from app.importer.workbook import WorkbookError

from .factories import HEADERS, row, workbook


def test_reads_a_row(tmp_path):
    (found,) = reader.parse(workbook([row(price=50.125, shares=-7, stop=55)]))
    assert (found.number, found.ticker, found.direction) == (4, "AAA", "short")
    assert (found.shares, found.entry_price, found.stop) == (7, Decimal("50.125"), 55)
    assert (found.entry_date, found.setup, found.open) == (date(2024, 3, 4), "breakout", False)
    assert (found.net, found.commission, found.problem) == (98, 2, None)


def test_columns_are_found_by_name_and_open_rows_noticed():
    (found,) = reader.parse(workbook([row(final=None)], headers=list(reversed(HEADERS))))
    assert found.open and found.ticker == "AAA"


@pytest.mark.parametrize("note", ["Stop Loss PLACEHOLDER (8%)", "stop estimated later"])
def test_a_placeholder_stop_is_estimated(note):
    assert reader.parse(workbook([row(note=note)]))[0].estimated
    assert not reader.parse(workbook([row()]))[0].estimated


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"Total Shares": None}, "shares"),
        ({"Total Shares": 0}, "shares"),
        ({"Entry Date": "soon"}, "date"),
        ({"Entry Price": "a lot"}, "price"),
        ({"Stop Loss": "n/a"}, "stop"),
        ({"Ticker": "A" * 50}, "ticker"),
    ],
)
def test_an_unusable_row_is_listed_with_its_reason(change, said):
    good, bad = reader.parse(workbook([row(), row(ticker="BBB") | change]))
    assert good.problem is None and bad.number == 5 and said in bad.problem


def test_a_missing_sheet_or_column_is_named():
    with pytest.raises(WorkbookError, match="Trade Log"):
        reader.parse(workbook([row()], sheet="Other"))
    with pytest.raises(WorkbookError, match="Stop Loss"):
        reader.parse(workbook([row()], headers=[h for h in HEADERS if h != "Stop Loss"]))


def test_refuses_what_it_cannot_read_safely(monkeypatch):
    with pytest.raises(WorkbookError, match="not an Excel"):
        reader.parse(b"just text")
    with pytest.raises(WorkbookError, match="5 MB"):
        reader.parse(b"x" * (reader.MAX_BYTES + 1))
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/sheet.xml", b"0" * (reader.MAX_UNPACKED + 1))
    with pytest.raises(WorkbookError, match="too large"):
        reader.parse(bomb.getvalue())
    monkeypatch.setattr(reader, "MAX_ROWS", 2)
    with pytest.raises(WorkbookError, match="rows"):
        reader.parse(workbook([row(), row(), row()]))


def rezip(content, change, compression=zipfile.ZIP_DEFLATED):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(content)) as old, zipfile.ZipFile(out, "w", compression) as new:
        for item in old.infolist():
            new.writestr(item.filename, change(item.filename, old.read(item)))
    return out.getvalue()


def test_rows_beyond_the_declared_size_of_the_sheet_are_read():
    def shrink(name, data):
        return re.sub(rb'<dimension ref="[^"]*"', b'<dimension ref="A1:L4"', data)

    content = rezip(workbook([row(), row("BBB")]), shrink)
    assert [r.ticker for r in reader.parse(content)] == ["AAA", "BBB"]


def test_unusual_compression_is_refused():
    content = rezip(workbook([row()]), lambda name, data: data, zipfile.ZIP_BZIP2)
    with pytest.raises(WorkbookError):
        reader.parse(content)


def test_a_huge_number_spoils_its_row_only():
    good, bad = reader.parse(workbook([row(), row("BBB", net=1e21)]))
    assert good.problem is None and "range" in bad.problem


def test_a_part_that_is_larger_than_it_says_is_refused():
    content = bytearray(rezip(workbook([row()]), lambda name, data: data + b" " * 5000))
    # the list of parts now claims that one of them is tiny
    entry = content.index(b"PK\x01\x02")
    content[entry + 24 : entry + 28] = (100).to_bytes(4, "little")
    with pytest.raises(WorkbookError):
        reader.parse(bytes(content))
