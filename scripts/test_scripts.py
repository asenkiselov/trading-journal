"""TD-005: the real copy only starts from a clean main branch."""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parent


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    (tmp_path / "scripts").mkdir()
    for name in ("real.sh", "user.sh", "sync.sh", "guard.sh"):
        if (SCRIPTS / name).exists():
            shutil.copy(SCRIPTS / name, tmp_path / "scripts" / name)
    git("init", "-b", "main")
    git("add", "-A")
    git("commit", "-m", "start")
    return tmp_path, git


def run(root):
    return subprocess.run(
        ["sh", "scripts/real.sh"], cwd=root, capture_output=True, text=True, timeout=30
    )


def test_refuses_uncommitted_changes(repo):
    root, _ = repo
    (root / "new.txt").write_text("x")
    result = run(root)
    assert result.returncode == 1 and "uncommitted" in result.stderr


def test_refuses_other_branches(repo):
    root, git = repo
    git("checkout", "-b", "feature")
    result = run(root)
    assert result.returncode == 1 and "main" in result.stderr


def test_start_scripts_ignore_inherited_network_and_database_settings(tmp_path):
    (tmp_path / ".env").write_text("POSTGRES_PASSWORD=x\nHOST=0.0.0.0\nDB_HOST=elsewhere\n")
    fake = tmp_path / "bin"
    fake.mkdir()
    for name in ("docker-compose", "colima"):
        (fake / name).write_text("#!/bin/sh\necho 1\n")
        (fake / name).chmod(0o755)
    script = (
        f'ROOT="{tmp_path}"; HOME="{tmp_path}"; . "{SCRIPTS / "common.sh"}"; '
        'echo "$HOST|${DB_HOST-unset}|${ALLOWED_HOSTS-unset}|'
        '${ALLOWED_ORIGINS-unset}|${COOKIE_SECURE-unset}"'
    )
    env = {
        "PATH": f"{fake}:/usr/bin:/bin",
        "HOST": "0.0.0.0",
        "ALLOWED_HOSTS": "*",
        "ALLOWED_ORIGINS": "http://evil.example.com",
        "COOKIE_SECURE": "1",
    }
    # common.sh puts its own tool folders first; the fakes are restored after it sets PATH
    script = script.replace('. "', f'PATH="{fake}:$PATH"; . "', 1)
    result = subprocess.run(
        ["sh", "-c", script], env=env, capture_output=True, text=True, timeout=30
    )
    assert result.stdout.strip().splitlines()[-1] == "127.0.0.1|unset|unset|unset|unset", (
        result.stderr
    )


def user_script(root, *args):
    return subprocess.run(
        ["sh", "scripts/user.sh", *args], cwd=root, capture_output=True, text=True, timeout=30
    )


def test_account_command_on_real_data_needs_a_clean_main_branch(repo):
    root, _ = repo
    (root / "new.txt").write_text("x")
    result = user_script(root, "real", "create", "ann")
    assert result.returncode == 1 and "uncommitted" in result.stderr


@pytest.mark.parametrize("args", [(), ("prod", "create", "ann"), ("dev",)])
def test_account_command_explains_how_to_use_it(repo, args):
    root, _ = repo
    result = user_script(root, *args)
    assert result.returncode == 2 and "Usage" in result.stderr


def test_start_up_leaves_typed_input_for_the_command(tmp_path):
    (tmp_path / ".env").write_text("POSTGRES_PASSWORD=x\n")
    fake = tmp_path / "bin"
    fake.mkdir()
    for name in ("docker-compose", "colima"):
        # like the real "exec -T", the fake reads all of its input
        (fake / name).write_text("#!/bin/sh\ncat >/dev/null\necho 1\n")
        (fake / name).chmod(0o755)
    script = (
        f'ROOT="{tmp_path}"; HOME="{tmp_path}"; PATH="{fake}:$PATH"; . "{SCRIPTS / "common.sh"}"; '
        'read -r line; echo "got=$line"'
    )
    result = subprocess.run(
        ["sh", "-c", script],
        input="typed\n",
        env={"PATH": f"{fake}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.stdout.strip().splitlines()[-1] == "got=typed", result.stderr


def sync_script(root, *args):
    return subprocess.run(
        ["sh", "scripts/sync.sh", *args], cwd=root, capture_output=True, text=True, timeout=30
    )


def test_syncing_real_data_needs_a_clean_main_branch(repo):
    root, _ = repo
    (root / "new.txt").write_text("x")
    result = sync_script(root, "real", "now")
    assert result.returncode == 1 and "uncommitted" in result.stderr


@pytest.mark.parametrize("args", [(), ("real",), ("prod", "now"), ("dev", "delete")])
def test_sync_command_explains_how_to_use_it(repo, args):
    root, _ = repo
    result = sync_script(root, *args)
    assert result.returncode == 2 and "Usage" in result.stderr
