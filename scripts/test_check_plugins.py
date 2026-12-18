"""Phase 10b: desk plugins use the app's connector and no longer write the workbook."""

import subprocess
import sys
from pathlib import Path

import check_plugins as cp
import pytest

SCRIPTS = Path(__file__).parent
TOOLS = cp.known_tools()


def plugin(root, name, text, extra=None):
    skill = root / name / "skills" / name
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(text)
    for rel, body in (extra or {}).items():
        path = skill / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    return root / name


def test_connector_tools_are_read():
    assert {"journal_room_today", "journal_offer_value", "journal_add_plan"} <= TOOLS
    assert all(name.startswith("journal_") for name in TOOLS)


def test_known_tools_pass(tmp_path):
    plugin(tmp_path, "keeper", "1. Call `journal_request_sync`, then `journal_get_sync_status`.\n")
    assert cp.find_problems(tmp_path, TOOLS) == []


def test_unknown_tool_reported_with_file_and_line(tmp_path):
    plugin(tmp_path, "keeper", "# Keeper\n\nThen `journal_delete_trade` it.\n")
    problems = cp.find_problems(tmp_path, TOOLS)
    assert len(problems) == 1
    assert "keeper/skills/keeper/SKILL.md:3" in problems[0]
    assert "journal_delete_trade" in problems[0]


@pytest.mark.parametrize(
    "line",
    [
        "Write the new row into the Trade Log.",
        "Download the newest Trading_Statistics_*.xlsx file.",
        "Recalculate with recalc.py before saving.",
        "Column F is the entry-time stop.",
        "Fill col N with the final date.",
        "Run `ingest --source manual` for every long.",
        "Then `open-position` with the actual price.",
        "Add closed shorts with `short_ledger.py add`.",
        "The state folder state/theses/ must be persisted between sessions.",
        "Download the workbook and write each new row.",
        "Run `close` on the thesis in trader-memory-core.",
        "Then trim the thesis in trader-memory-core.",
        "Open Trading-Statistics_12_dec.xlsx first.",
        "Open the newest Trading Statistics file.",
        "Then update the Performance section of operator-state.md.",
        "Run drawdown-circuit-breaker against the state.",
        "Open the spreadsheet and add a row for each trade.",
        "Record the trade in the sheet.",
        "Mirror each trade into trade memory.",
    ],
)
def test_workbook_and_memory_writes_reported(tmp_path, line):
    plugin(tmp_path, "desk", f"# Desk\n{line}\n")
    problems = cp.find_problems(tmp_path, TOOLS)
    assert problems and "desk/skills/desk/SKILL.md:2" in problems[0]


def test_references_are_checked_too(tmp_path):
    plugin(
        tmp_path,
        "desk",
        "# Desk\n",
        {
            "references/journal-schema.md": "| A | # | formula |\n"
            "Only the Trade Log is written to by hand.\n"
        },
    )
    assert any("references/journal-schema.md:2" in p for p in cp.find_problems(tmp_path, TOOLS))


def test_archive_wording_passes(tmp_path):
    plugin(
        tmp_path,
        "desk",
        "The workbook is a read-only archive. Never write to it; the app is the record.\n",
    )
    assert cp.find_problems(tmp_path, TOOLS) == []


def test_plain_words_pass(tmp_path):
    plugin(
        tmp_path,
        "desk",
        "Open count vs the open-position limit. A column of figures. In this column I list them.\n"
        "The old workbook is an archive. drawdown-circuit-breaker is no longer used.\n",
    )
    assert cp.find_problems(tmp_path, TOOLS) == []


def test_one_plugin_folder_or_a_parent_both_work(tmp_path):
    one = plugin(tmp_path, "keeper", "Use `journal_nope`.\n")
    assert cp.find_problems(one, TOOLS) == cp.find_problems(tmp_path, TOOLS)
    assert len(cp.find_problems(one, TOOLS)) == 1


def test_a_folder_with_no_plugin_is_a_problem(tmp_path):
    assert cp.find_problems(tmp_path, TOOLS) == [f"{tmp_path}: no plugin found"]


def test_synced_copy_must_match(tmp_path):
    source = tmp_path / "source"
    synced = tmp_path / "synced"
    plugin(source, "keeper", "Use `journal_get_account`.\n")
    plugin(synced, "keeper", "Old text.\n", {"references/journal-schema.md": "old\n"})
    problems = cp.compare_synced(source, synced)
    assert any("keeper/skills/keeper/SKILL.md" in p and "differs" in p for p in problems)
    assert any("journal-schema.md" in p and "only in the synced copy" in p for p in problems)


def test_synced_copy_missing_a_plugin(tmp_path):
    plugin(tmp_path / "source", "keeper", "x\n")
    (tmp_path / "synced").mkdir()
    assert cp.compare_synced(tmp_path / "source", tmp_path / "synced") == [
        "keeper: not in the synced copy"
    ]


def test_synced_copy_that_matches_passes(tmp_path):
    for side in ("source", "synced"):
        plugin(tmp_path / side, "keeper", "Use `journal_get_account`.\n")
    assert cp.compare_synced(tmp_path / "source", tmp_path / "synced") == []


def run(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "check_plugins.py"), *map(str, args)],
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_command_exit_codes(tmp_path):
    plugin(tmp_path / "good", "keeper", "Use `journal_get_account`.\n")
    plugin(tmp_path / "bad", "keeper", "Write it to the Trade Log.\n")
    ok, bad = run(tmp_path / "good"), run(tmp_path / "bad")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert bad.returncode == 1 and "Trade Log" in bad.stdout


def test_command_with_synced(tmp_path):
    plugin(tmp_path / "source", "keeper", "Use `journal_get_account`.\n")
    plugin(tmp_path / "synced", "keeper", "old\n")
    result = run(tmp_path / "source", "--synced", tmp_path / "synced")
    assert result.returncode == 1 and "differs" in result.stdout


@pytest.mark.parametrize(
    "line",
    [
        "Never write to the workbook.",
        "Do not update the workbook; the app is the record.",
        "Never close a trade in trader-memory-core.",
        "Do not run drawdown-circuit-breaker.",
        "The old Trading Statistics workbook is a read-only archive.",
        "trader-memory-core is no longer kept.",
    ],
)
def test_prohibitions_pass(tmp_path, line):
    plugin(tmp_path, "desk", f"{line}\n")
    assert cp.find_problems(tmp_path, TOOLS) == []


def test_plugin_json_description_is_checked(tmp_path):
    root = plugin(tmp_path, "keeper", "Use `journal_get_account`.\n")
    (root / ".claude-plugin").mkdir()
    (root / ".claude-plugin" / "plugin.json").write_text(
        '{"name": "keeper", "description": "Logs fills into the Trading Statistics workbook."}'
    )
    problems = cp.find_problems(tmp_path, TOOLS)
    assert len(problems) == 1 and "keeper/.claude-plugin/plugin.json:1" in problems[0]


def test_synced_plugin_json_must_match(tmp_path):
    for side, text in (("source", "new"), ("synced", "old")):
        root = plugin(tmp_path / side, "keeper", "x\n")
        (root / ".claude-plugin").mkdir()
        (root / ".claude-plugin" / "plugin.json").write_text(text)
    assert any(
        "plugin.json" in p for p in cp.compare_synced(tmp_path / "source", tmp_path / "synced")
    )
