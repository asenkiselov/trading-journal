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
    for name in ("real.sh", "user.sh", "sync.sh", "backup.sh", "guard.sh"):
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


def backup(root, *args):
    return subprocess.run(
        ["sh", "scripts/backup.sh", *args], cwd=root, capture_output=True, text=True, timeout=30
    )


@pytest.mark.parametrize("args", [[], ["real"], ["prod", "now"], ["dev", "destroy"]])
def test_backup_command_explains_how_to_use_it(repo, args):
    result = backup(repo[0], *args)
    assert result.returncode == 2 and "Usage" in result.stderr


@pytest.mark.parametrize("action", ["setup", "now", "list", "test", "restore"])
def test_backing_up_real_data_needs_a_clean_main_branch(repo, action):
    root, git = repo
    git("checkout", "-b", "feature")
    result = backup(root, "real", action)
    assert result.returncode == 1 and "main" in result.stderr


def test_the_backup_folder_reaches_only_the_real_copy(tmp_path):
    (tmp_path / ".env").write_text('POSTGRES_PASSWORD=x\nBACKUP_DIR="/tmp/My Drive/b"\n')
    fake = tmp_path / "bin"
    fake.mkdir()
    for name in ("docker-compose", "colima"):
        (fake / name).write_text("#!/bin/sh\necho 1\n")
        (fake / name).chmod(0o755)
    script = (
        f'ROOT="{tmp_path}"; HOME="{tmp_path}"; PATH="{fake}:$PATH"; . "{SCRIPTS / "common.sh"}"; '
        'echo "${BACKUP_DIR-unset}|$BACKUP_FOLDER"; use_backups; echo "$BACKUP_DIR"'
    )
    env = {"PATH": f"{fake}:/usr/bin:/bin", "PG_EXEC": "something-else"}
    result = subprocess.run(
        ["sh", "-c", script], env=env, capture_output=True, text=True, timeout=30
    )
    assert result.stdout.strip().splitlines()[-2:] == ["unset|/tmp/My Drive/b", "/tmp/My Drive/b"]


def test_the_real_copy_will_not_start_on_an_unfinished_restore(repo, tmp_path):
    root, git = repo
    (root / "scripts" / "common.sh").write_text(
        'data_folder() { DATA_DIR="$ROOT/../data-$1"; mkdir -p "$DATA_DIR"; }\n'
        "use_backups() { :; }\n"
    )
    git("add", "-A")
    git("commit", "-m", "stand-in")
    (root.parent / "data-real").mkdir()
    (root.parent / "data-real" / ".restore-incomplete").write_text("")
    result = run(root)
    assert result.returncode == 1 and "restore" in result.stderr


@pytest.mark.parametrize(
    "command", [["user.sh", "real", "create", "x"], ["sync.sh", "real", "now"]]
)
def test_real_data_commands_wait_for_an_unfinished_restore(repo, command):
    root, git = repo
    (root / "scripts" / "common.sh").write_text(
        'data_folder() { DATA_DIR="$ROOT/../data-$1"; mkdir -p "$DATA_DIR"; }\n'
        "use_backups() { :; }\n"
    )
    git("add", "-A")
    git("commit", "-m", "stand-in")
    (root.parent / "data-real").mkdir(exist_ok=True)
    (root.parent / "data-real" / ".restore-incomplete").write_text("")
    result = subprocess.run(
        ["sh", f"scripts/{command[0]}", *command[1:]],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1 and "restore" in result.stderr


def connector(*args, env=None):
    return subprocess.run(
        ["sh", str(SCRIPTS / "connector.sh"), *args],
        capture_output=True, text=True, timeout=60, env=env,
    )  # fmt: skip


@pytest.mark.parametrize(
    "args",
    [(), ("real",), ("prod", "trading-journal-agent-x"), ("real", "other-item"),
     ("real", "tj_made-up-key")],
)  # fmt: skip
def test_connector_explains_how_to_use_it(args):
    result = connector(*args)
    assert result.returncode == 2 and "Usage" in result.stderr
    # stdout carries the MCP protocol, so nothing else may go there
    assert result.stdout == ""


def test_connector_reads_the_key_from_the_keychain_item_and_the_copys_port(tmp_path):
    # a stand-in for uv records what the connector would be started with
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "uv").write_text('#!/bin/sh\necho "$@" > "$RECORD"\n')
    (fake / "uv").chmod(0o755)
    record = tmp_path / "record"
    env = {"PATH": f"{fake}:/usr/bin:/bin", "HOME": str(tmp_path), "RECORD": str(record)}
    result = connector("real", "trading-journal-agent-1-desk", "--files-dir", "/x", env=env)
    assert result.returncode == 0, result.stderr
    started = record.read_text()
    assert "--key-item trading-journal-agent-1-desk" in started
    assert "--url http://127.0.0.1:8400" in started and "--files-dir /x" in started
    assert result.stdout == ""
