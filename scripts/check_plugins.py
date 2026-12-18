#!/usr/bin/env python3
"""Check desk plugins against the app's connector (phase 10b, D-027). Standard library only.

check_plugins.py FOLDER               every journal_* tool a plugin names exists in the connector,
                                      and no step still writes the workbook or the trade memory
check_plugins.py FOLDER --synced DIR  also: the synced copy in DIR matches FOLDER, file by file

FOLDER is one plugin (it holds skills/) or a folder of plugins. Exit 1 with one line per problem.
"""

import argparse
import re
import sys
from pathlib import Path

CONNECTOR = Path(__file__).resolve().parent.parent / "backend" / "app" / "connector"
TOOL_NAME = re.compile(r"\bjournal_[a-z_]+\b")
REGISTERED = re.compile(r"\btool\(\s*server,\s*\"(journal_[a-z_]+)\"")

# steps that belong to the retired workbook and trade-memory record (D10b-2, D10b-7)
RETIRED = [
    ("workbook sheet", re.compile(r"\bTrade Log\b")),
    ("workbook file", re.compile(r"(?i:Trading[ _-]Statistics)|\.xlsx\b")),
    ("workbook write", re.compile(r"(?i)\b(?:download|write|update|save)\b[^.]*\bworkbook\b")),
    ("workbook recalculation", re.compile(r"\brecalc\.py\b")),
    # a column letter; "in this column I list" is a sentence, not a column
    ("workbook column", re.compile(r"\b(?i:col|column)\s+(?:[A-HJ-Z]|I(?!\s+[a-z]))\b")),
    (
        "trade-memory write",
        # the commands, not the words: "the open-position limit" is fine
        re.compile(
            r"ingest\s+--source|`open-position`|open-position\s+--|transition\s+ENTRY_READY"
        ),
    ),
    (
        "trade-memory write",
        re.compile(
            r"(?i)`?\b(?:close|trim|ingest|mirror)\b`?[^.]*\b(?:trader-memory-core|trade memory)\b"
        ),
    ),
    (
        "sheet write",
        re.compile(
            r"(?i)\b(?:add|write|record|enter)\b[^.]*\b(?:spreadsheet|sheet)\b"
            r"|\b(?:spreadsheet|sheet)\b[^.]*\b(?:add|write|record)\b[^.]*\brows?\b"
        ),
    ),
    ("operator-state performance", re.compile(r"(?i)\bPerformance section\b")),
    ("circuit breaker", re.compile(r"(?i)\b(?:run|use)\s+drawdown-circuit-breaker\b")),
    ("short ledger", re.compile(r"\bshort_ledger\.py\b")),
    ("trade-memory state", re.compile(r"\bstate/theses\b")),
]


# a line that forbids or retires a step names it without asking for it
PROHIBITION = re.compile(r"(?i)\b(?:never|do not|don't|no longer|read-only)\b")


def known_tools(connector=CONNECTOR):
    """The tool names the connector registers, read from its source without importing it."""
    names = set()
    for path in sorted(Path(connector).glob("*.py")):
        names.update(REGISTERED.findall(path.read_text(encoding="utf-8")))
    return names


def plugins(folder):
    folder = Path(folder)
    if (folder / "skills").is_dir():
        return [folder]
    return sorted(p for p in folder.iterdir() if (p / "skills").is_dir()) if folder.is_dir() else []


def _texts(plugin):
    texts = sorted(p for p in (plugin / "skills").rglob("*.md") if p.is_file())
    manifest = plugin / ".claude-plugin" / "plugin.json"
    return texts + [manifest] if manifest.is_file() else texts


def find_problems(folder, tools):
    found = plugins(folder)
    if not found:
        return [f"{folder}: no plugin found"]
    problems = []
    for plugin in found:
        for path in _texts(plugin):
            where = f"{plugin.name}/{path.relative_to(plugin).as_posix()}"
            lines = path.read_text(encoding="utf-8").splitlines()
            for number, line in enumerate(lines, 1):
                for name in TOOL_NAME.findall(line):
                    if name not in tools:
                        problems.append(f"{where}:{number}: unknown tool {name}")
                if PROHIBITION.search(line):
                    continue
                for label, pattern in RETIRED:
                    match = pattern.search(line)
                    if match:
                        problems.append(f"{where}:{number}: {label}: {match.group()}")
    return problems


def _files(plugin):
    found = [
        p for d in ("skills", ".claude-plugin") for p in (plugin / d).rglob("*") if p.is_file()
    ]
    return {p.relative_to(plugin).as_posix() for p in found}


def compare_synced(folder, synced):
    problems = []
    for plugin in plugins(folder):
        other = Path(synced) / plugin.name
        if not (other / "skills").is_dir():
            problems.append(f"{plugin.name}: not in the synced copy")
            continue
        ours, theirs = _files(plugin), _files(other)
        for rel in sorted(ours - theirs):
            problems.append(f"{plugin.name}/{rel}: not in the synced copy")
        for rel in sorted(theirs - ours):
            problems.append(f"{plugin.name}/{rel}: only in the synced copy")
        for rel in sorted(ours & theirs):
            if (plugin / rel).read_bytes() != (other / rel).read_bytes():
                problems.append(f"{plugin.name}/{rel}: differs from the synced copy")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--synced", type=Path)
    args = parser.parse_args(argv)
    tools = known_tools()
    if not tools:
        print(f"no connector tools found in {CONNECTOR}")
        return 1
    problems = find_problems(args.folder, tools)
    if args.synced:
        problems += compare_synced(args.folder, args.synced)
    for line in problems:
        print(line)
    if problems:
        return 1
    print(f"ok: {len(plugins(args.folder))} plugin(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
