"""Nothing wrong is written, and nothing is taken away."""

from .factories import row, workbook
from .test_api import apply, closed, detail, setup_id, state


def two_entries(trade):
    trade("AAA", "buy", day=4)
    trade("AAA", "buy", quantity="5", price="55", day=5)
    trade("AAA", "sell", quantity="15", price="60", day=7)


ADD = dict(shares=5, day=5, price=55, stop=50, setup="ADD - N/A, none", note="second")


def test_rows_that_give_one_entry_different_stops_save_neither(api, trade, upload):
    closed(trade)
    setup_id(api)
    shown = upload([row(note="a"), row(stop=41, note="b")])
    ref = next(iter(shown["entries"]))
    for found in shown["rows"]:
        body = {"decision": "link", "entries": [ref]}
        assert api.put(f"/api/import/rows/{found['id']}", json=body).status_code == 200
    preview = state(api)["preview"]["trades"][0]
    assert "different stops" in preview["problems"][0] and preview["stops"] == 0


def test_an_adds_row_alone_sets_no_plan_or_setup(api, trade, upload):
    two_entries(trade)
    setup_id(api)
    upload([row(day=9), row(**ADD)])  # the entry's row does not match yet
    assert apply(api).status_code == 200
    after = detail(api)
    assert (after["noPlan"], after["setup"]) == (False, None)
    upload([row(), row(**ADD)])
    assert apply(api).status_code == 200
    assert detail(api)["setup"]["name"] == "breakout"


def test_notes_are_only_ever_added_to(api, trade, upload):
    two_entries(trade)
    setup_id(api)
    upload([row(note="first"), row(**ADD)])
    assert apply(api).status_code == 200
    upload([row(note="first")])  # the add's row is gone from the file
    assert apply(api).status_code == 200
    assert detail(api)["notes"] == "first\n\nsecond"
    upload([row(note="corrected", price=50.01), row(**ADD)])
    assert apply(api).status_code == 200
    assert detail(api)["notes"] == "first\n\nsecond\n\ncorrected"


def test_decisions_survive_a_wrong_file_and_a_spoilt_cell(api, trade, upload):
    closed(trade)
    shown = upload([row()])
    body = {"decision": "skip", "note": "paper"}
    api.put(f"/api/import/rows/{shown['rows'][0]['id']}", json=body)
    upload([row("OTHER")])
    spoilt = upload([row() | {"Net P&L $": "#DIV/0!"}])
    assert spoilt["rows"][0]["status"] == "unreadable"
    back = upload([row()])
    assert [(r["status"], r["skipNote"]) for r in back["rows"]] == [("skipped", "paper")]


def test_a_retired_setup_is_not_given(api, trade, upload):
    closed(trade)
    mine = setup_id(api, "Mine")
    upload([row()])
    api.put("/api/import/setup-map", json={"text": "breakout", "setupId": mine})
    api.patch(f"/api/setups/{mine}", json={"retired": True})
    assert apply(api).status_code == 409


def test_only_the_na_texts_are_preset(api, trade, upload):
    texts = ["N/A - ungated", "SHORT - N/A - ungated", "ADD - N/A, none", "Flag, earnings N/A", ""]
    shown = upload([row(setup=text, day=n + 4) for n, text in enumerate(texts)])
    assert [t["noPlan"] for t in shown["setupTexts"]] == [True, True, True, False, False]


def test_the_preview_shows_what_would_be_written(api, trade, upload):
    closed(trade)
    setup_id(api)
    (shown,) = upload([row()])["preview"]["trades"]
    assert shown["rows"] == [4] and shown["stopPrices"] == ["45"]
    assert (shown["setupName"], shown["noteText"]) == ("breakout", "made-up note")


def test_unusable_text_and_files_are_refused_politely(api, trade, upload):
    closed(trade)
    shown = upload([row()])
    body = {"decision": "skip", "note": "a\x00b"}
    assert api.put(f"/api/import/rows/{shown['rows'][0]['id']}", json=body).status_code == 422
    assert api.put("/api/import/setup-map", json={"text": "a\x00"}).status_code == 422
    odd = bytearray(workbook([row()]))
    odd[odd.index(b"PK\x01\x02") + 6] = 99  # a zip version nobody supports
    assert api.post("/api/import/workbook", content=bytes(odd)).status_code == 422


def alike(api, trade):
    """Two rows alike in all but what they say, linked to different entries."""
    closed(trade)
    trade("AAA", "buy", day=11)
    trade("AAA", "sell", price="60", day=13)
    shown = upload_rows(api, [row(day=20, note="one"), row(day=20, stop=46, note="two")])
    refs = sorted(shown["entries"], key=lambda r: shown["entries"][r]["date"])
    for found, ref in zip(shown["rows"], refs, strict=True):
        body = {"decision": "link", "entries": [ref]}
        assert api.put(f"/api/import/rows/{found['id']}", json=body).status_code == 200
    return refs


def upload_rows(api, rows):
    response = api.post("/api/import/workbook", content=workbook(rows))
    assert response.status_code == 200, response.text
    return response.json()


def links(shown):
    return {r["note"]: (r["how"], r["entries"]) for r in shown["rows"]}


def test_a_look_alike_row_keeps_its_own_link_when_edited_or_moved(api, trade):
    first, second = alike(api, trade)
    moved = upload_rows(api, [row(day=20, stop=46, note="two"), row(day=20, stop=47, note="one")])
    assert links(moved) == {"one": ("linked", [first]), "two": ("linked", [second])}
    assert moved["warnings"] == []


def test_look_alikes_that_all_changed_lose_their_links_and_say_so(api, trade):
    alike(api, trade)
    changed = upload_rows(api, [row(day=20, stop=44, note="x"), row(day=20, stop=43, note="y")])
    assert [r["how"] for r in changed["rows"]] == [None, None]
    assert "not carried over" in changed["warnings"][0]


def test_a_row_that_left_the_file_cannot_be_decided(api, trade, upload):
    closed(trade)
    shown = upload([row()])
    upload([row("BBB")])
    old = shown["rows"][0]["id"]
    for body in ({"decision": "link", "entries": ["x"]}, {"decision": "skip", "note": "n"}):
        assert api.put(f"/api/import/rows/{old}", json=body).status_code == 409


def test_a_note_that_is_part_of_a_longer_one_is_still_added(api, trade, upload):
    two_entries(trade)
    setup_id(api)
    upload([row(note="added on the pullback; target 150")])
    assert apply(api).status_code == 200
    upload([row(note="added on the pullback; target 150"), row(**(ADD | {"note": "added"}))])
    assert apply(api).status_code == 200
    assert detail(api)["notes"] == "added on the pullback; target 150\n\nadded"
