"""Spec 7 properties 5 and 7 for research uploads (Hypothesis).

5: whatever is uploaded later under a key, every earlier version stays exactly as it was.
7: a bad upload leaves no row and no file behind.
"""

import base64
import json

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import text

from tests.research.helpers import JPEG, PDF, PNG, encoded, research

GOOD_FILES = st.lists(st.sampled_from([PNG, JPEG, PDF]), max_size=2)
BAD_FILE = st.one_of(
    st.binary(max_size=40)
    .filter(lambda b: not b.startswith((b"\x89PNG", b"\xff\xd8\xff", b"%PDF-", b"RIFF")))
    .map(encoded),
    st.just({"name": "a.png", "data": "***"}),
    st.just({"name": "", "data": base64.b64encode(PNG).decode()}),
)
TEXT = st.text(max_size=60).filter(lambda t: "\x00" not in t)


def versions(db):
    rows = db.execute(text(
        "select v.id, v.number, v.markdown, v.verdict, v.title, v.content_hash,"
        " coalesce(json_agg(f.content_hash order by f.position)"
        " filter (where f.id is not null), '[]')"
        " from analysis_versions v left join analysis_files f on f.version_id = v.id"
        " group by v.id order by v.id"
    )).all()  # fmt: skip
    db.rollback()
    return {str(r[0]): json.dumps([str(x) for x in r[1:]]) for r in rows}


def stored(settings_):
    folder = settings_.data_dir / "research"
    return sorted(str(p) for p in folder.rglob("*") if p.is_file()) if folder.exists() else []


@settings(max_examples=30, deadline=None, suppress_health_check=list(HealthCheck))
@given(
    uploads=st.lists(
        st.tuples(TEXT, st.sampled_from(["FAIL", "CONDITIONAL_PASS", None]), GOOD_FILES),
        min_size=1,
        max_size=4,
    )
)
def test_earlier_versions_never_change(agent, db, uploads):
    key = f"k{len(versions(db))}"  # each example adds to its own analysis
    seen = {}
    for markdown, verdict, files in uploads:
        body = research(key=key, markdown=markdown, verdict=verdict,
                        files=[encoded(f, f"f{i}") for i, f in enumerate(files)])  # fmt: skip
        response = agent.post("/api/analyses", json=body)
        assert response.status_code in (200, 201), response.text
        now = versions(db)
        assert {k: now[k] for k in seen} == seen
        seen = now


@settings(max_examples=40, deadline=None, suppress_health_check=list(HealthCheck))
@given(
    good=GOOD_FILES,
    bad=BAD_FILE,
    place=st.integers(0, 2),
    title=st.sampled_from(["ok", "", "x" * 201]),
)
def test_a_bad_upload_leaves_nothing(agent, db, live_settings, good, bad, place, title):
    before, files_before = versions(db), stored(live_settings)
    files = [encoded(f, f"f{i}") for i, f in enumerate(good)]
    files.insert(min(place, len(files)), bad)
    response = agent.post("/api/analyses", json=research(title=title, files=files))
    assert response.status_code in (413, 422), response.text
    assert versions(db) == before and stored(live_settings) == files_before
