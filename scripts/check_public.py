#!/usr/bin/env python3
"""Fail if anything private would reach the public repository. Standard library only.

check_public.py             checks what is staged
check_public.py --history   checks every commit: files, messages and addresses
check_public.py --message F checks a commit message file
"""

import fnmatch
import re
import subprocess
import sys
from pathlib import Path

# matched without regard to case, against the whole path and against the file name
PRIVATE_PATHS = [
    "decisions.md",
    "dependencies.md",
    "technology_decisions.md",
    "implementation_plan.md",
    "*-discovery.md",
    "*-spec.md",
    "phase*.md",
    "claude-global-appbuilding-skills*",
    "desk-plugins*",
    ".env",
    ".env.*",
    "*.env",
    "data/*",
    "*.xlsx",
    "*.xls",
    "*.csv",
    "*.pdf",
    "*.xml",
    "*.sqlite",
    "*.db",
    "*.sql",
    "*.dump",
    "*.zip",
    "*.gz",
    "*.png",
    "*.jpg",
    "*.jpeg",
]
PUBLIC_EXCEPTIONS = [".env.example", "frontend/*.png", "frontend/*.jpg"]
BINARY_ALLOWED = ["frontend/*.png", "frontend/*.jpg", "frontend/*.ico", "frontend/*.woff2"]
LOCK_FILES = ("uv.lock", "package-lock.json")
ALLOWED_EMAIL = re.compile(
    r"(@users\.noreply\.github\.com|@example\.(com|org)"
    r"|^noreply@(anthropic|github)\.com|^support@github\.com)$"
)
LONG_DIGITS = "long digit string that looks like a token"
RULES = [
    ("IBKR account number", re.compile(r"(?<![A-Za-z0-9])D?U(?!000000)\d{7,8}(?!\d)", re.I)),
    (LONG_DIGITS, re.compile(r"(?<![\d.])\d{18,}(?!\d)")),
    ("email address", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}")),
    ("personal folder path", re.compile(r"/Users/[A-Za-z0-9._-]+")),
]


def _matches(path, patterns):
    lower = path.lower()
    name = lower.rsplit("/", 1)[-1]
    return any(
        fnmatch.fnmatchcase(lower, p.lower()) or fnmatch.fnmatchcase(name, p.lower())
        for p in patterns
    )


def _scan(where, text, skip=()):
    problems = []
    for name, pattern in RULES:
        if name in skip:
            continue
        for match in pattern.finditer(text):
            if name == "email address" and ALLOWED_EMAIL.search(match.group()):
                continue
            problems.append(f"{where}:{text.count(chr(10), 0, match.start()) + 1}: {name}")
    return problems


def find_problems(path, content):
    """Return problem descriptions for one file. Never includes a matched value."""
    if _matches(path, PRIVATE_PATHS) and not _matches(path, PUBLIC_EXCEPTIONS):
        return [f"private file: {path}"]
    if _scan("name", path):
        return ["a file name holds private data"]
    try:
        text = content.decode("utf-8")
        binary = "\0" in text
    except UnicodeDecodeError:
        binary = True
    if binary:
        return [] if _matches(path, BINARY_ALLOWED) else [f"binary file: {path}"]
    return _scan(path, text, skip=(LONG_DIGITS,) if path.endswith(LOCK_FILES) else ())


def _git(root, *args):
    result = subprocess.run(["git", *args], cwd=root, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed")
    return result.stdout


def _require_root(root):
    top = _git(root, "rev-parse", "--show-toplevel").decode().strip()
    if Path(top).resolve() != Path(root).resolve():
        raise RuntimeError("not the root of a repository")


def check_repository(root):
    """Check the staged content of every tracked file."""
    _require_root(root)
    paths = [p for p in _git(root, "ls-files", "-z").decode().split("\0") if p]
    if not paths:
        raise RuntimeError("nothing is tracked, so nothing was checked")
    problems = []
    for path in paths:
        # ":0:" keeps a name such as "0:notes.txt" from being read as git stage syntax
        problems += find_problems(path, _git(root, "show", f":0:{path}"))
    return problems


def check_history(root):
    """Check every commit on every branch, so removed secrets are still found."""
    _require_root(root)
    commits = _git(root, "rev-list", "--all").decode().split()
    if not commits:
        raise RuntimeError("there are no commits, so nothing was checked")
    problems, seen = [], set()
    for commit in commits:
        short = commit[:8]
        fields = _git(root, "show", "-s", "--format=%ae%x00%ce%x00%B", commit).decode()
        author, committer, message = fields.split("\0", 2)
        for address in (author, committer):
            if not ALLOWED_EMAIL.search(address):
                problems.append(f"commit {short}: personal address as author or committer")
        # update bots quote other projects' release notes
        if not author.endswith("[bot]@users.noreply.github.com"):
            problems += _scan(f"commit {short} message", message)
        changed = (
            _git(
                root,
                "diff-tree",
                "-r",
                "-z",
                "--root",
                "-m",
                "--no-commit-id",
                "--diff-filter=AMT",
                commit,
            )
            .decode()
            .split("\0")
        )
        for meta, path in zip(changed[0::2], changed[1::2], strict=False):
            blob = meta.split()[3]
            if (blob, path) not in seen:
                seen.add((blob, path))
                found = find_problems(path, _git(root, "cat-file", "blob", blob))
                problems += [f"commit {short}: {problem}" for problem in found]
    return problems


def main(argv):
    root = Path(__file__).resolve().parent.parent
    try:
        if argv[:1] == ["--history"]:
            problems = check_history(root)
        elif argv[:1] == ["--message"]:
            problems = _scan("commit message", Path(argv[1]).read_text(errors="replace"))
        else:
            problems = check_repository(root)
    except RuntimeError as error:
        print(f"Public-files check could not run: {error}", file=sys.stderr)
        return 2
    for problem in problems:
        print(problem, file=sys.stderr)
    print("Public-files check: " + (f"{len(problems)} problem(s)" if problems else "clean"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
