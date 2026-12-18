"""D-032: the check that stops private data reaching the public repository."""

import subprocess

import check_public as cp
import pytest

# built at run time so this file does not itself trip the check
ACCOUNT = "U" + "1234567"
TOKEN = "9" * 24
EMAIL = "someone" + "@" + "gmail.com"
HOME = "/Users/" + "someone/work"


@pytest.mark.parametrize(
    "text", [ACCOUNT, f"account={ACCOUNT}.", TOKEN, f"t={TOKEN}&q=1", EMAIL, HOME]
)
def test_private_content_is_reported(text):
    assert cp.find_problems("src/a.py", text.encode())


@pytest.mark.parametrize(
    "text",
    [
        "12345678+name@users.noreply.github.com",
        "noreply@anthropic.com",
        "user@example.com",
        "U0000001",
        "123456789012345",
        "/Users/<name>/x",
        "@types/node",
        "actions/checkout@v4",
    ],
)
def test_harmless_content_passes(text):
    assert cp.find_problems("src/a.py", text.encode()) == []


@pytest.mark.parametrize(
    "path",
    [
        "decisions.md",
        "2-data-intake-spec.md",
        "1-trade-journal-discovery.md",
        "phase1a_results.md",
        "technology_decisions.md",
        "implementation_plan.md",
        "dependencies.md",
        ".env",
        "backend/.env",
        "data/x.json",
        "book.xlsx",
        "report.pdf",
        "spikes/flex_check/out.xml",
        "claude-global-appbuilding-skills/README.md",
        "desk-plugins/journal-keeper/skills/journal-keeper/SKILL.md",
        "desk-plugins/SWITCHOVER.md",
    ],
)
def test_private_files_are_reported_even_if_empty(path):
    assert cp.find_problems(path, b"")


@pytest.mark.parametrize(
    "path", ["README.md", ".env.example", "naming_conventions.md", "compose.yaml"]
)
def test_public_files_are_allowed(path):
    assert cp.find_problems(path, b"hello") == []


def test_lock_files_may_hold_long_hashes_but_not_emails():
    assert cp.find_problems("backend/uv.lock", TOKEN.encode()) == []
    assert cp.find_problems("backend/uv.lock", EMAIL.encode())


def test_values_are_not_echoed():
    message = " ".join(cp.find_problems("a.py", f"{ACCOUNT} {TOKEN} {EMAIL}".encode()))
    assert ACCOUNT not in message and TOKEN not in message and EMAIL not in message


def test_checks_what_is_staged_not_what_is_on_disk(tmp_path):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init")
    (tmp_path / "a.txt").write_text(TOKEN)
    git("add", "a.txt")
    (tmp_path / "a.txt").write_text("clean now")
    assert cp.check_repository(tmp_path)
    git("add", "a.txt")
    assert cp.check_repository(tmp_path) == []


def test_an_empty_or_missing_repository_is_an_error(tmp_path):
    with pytest.raises(RuntimeError):
        cp.check_repository(tmp_path)


NUMBER = "1234567"


@pytest.mark.parametrize(
    "text",
    [
        f"U{NUMBER}_20240101",
        f"x_U{NUMBER}",
        "D" + f"U{NUMBER}",
        f"u{NUMBER}",
    ],
)
def test_account_numbers_in_report_file_names_and_paper_accounts(text):
    assert cp.find_problems("src/a.py", text.encode())


@pytest.mark.parametrize(
    "path",
    [
        "a.CSV",
        "a.PDF",
        "Book.XLSX",
        "a.xls",
        ".env.local",
        ".env.real",
        "prod.env",
        "j.sqlite",
        "dump.sql",
        "a.zip",
        "flex.xml",
        "docs/decisions.md",
        "docs/Phase1_plan.md",
        "shot.png",
        "docs/shot.JPG",
    ],
)
def test_more_private_files(path):
    assert cp.find_problems(path, b"")


@pytest.mark.parametrize("content", [b"\x00\x01", "secret".encode("utf-16"), b"\xff\xfe\xfa"])
def test_binary_files_are_refused(content):
    assert cp.find_problems("notes.txt", content)


def test_pictures_belonging_to_the_screens_are_allowed():
    assert cp.find_problems("frontend/public/logo.png", b"\x89PNG\x00") == []


def test_file_names_are_checked():
    assert cp.find_problems(f"U{NUMBER}.txt", b"hello")


def make_repo(tmp_path):
    def git(*args, email="1+a@users.noreply.github.com"):
        subprocess.run(
            ["git", "-c", "user.name=a", "-c", f"user.email={email}", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    git("init")
    return git


def test_odd_file_name_is_still_read(tmp_path):
    git = make_repo(tmp_path)
    (tmp_path / "notes.txt").write_text("clean")
    (tmp_path / "0:notes.txt").write_text(TOKEN)
    git("add", "-A")
    assert cp.check_repository(tmp_path)


def commit(git, tmp_path, text, message="m", **kwargs):
    (tmp_path / "a.txt").write_text(text)
    git("add", "-A")
    git("commit", "-m", message, **kwargs)


def test_history_finds_a_secret_that_was_later_removed(tmp_path):
    git = make_repo(tmp_path)
    commit(git, tmp_path, TOKEN)
    commit(git, tmp_path, "clean")
    assert cp.check_repository(tmp_path) == []
    assert cp.check_history(tmp_path)


def test_history_checks_messages_and_author_addresses(tmp_path):
    git = make_repo(tmp_path)
    commit(git, tmp_path, "one", message=f"account U{NUMBER}")
    assert cp.check_history(tmp_path)
    git("checkout", "--orphan", "other")
    git("branch", "-D", "master" if "master" in cp._git(tmp_path, "branch").decode() else "main")
    commit(git, tmp_path, "two", email=EMAIL)
    problems = " ".join(cp.check_history(tmp_path))
    assert "address" in problems and EMAIL not in problems


def test_clean_history_passes(tmp_path):
    git = make_repo(tmp_path)
    commit(git, tmp_path, "one", message="x\n\nCo-Authored-By: C <noreply@anthropic.com>")
    assert cp.check_history(tmp_path) == []
