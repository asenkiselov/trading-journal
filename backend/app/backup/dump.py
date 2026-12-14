"""PostgreSQL's own tools, run beside the database so their version always matches it."""

import os
import re
import shlex
import subprocess

from app.backup.errors import BackupError

DATABASE_NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")
# seconds; a tool that hangs must not hold up the next backup for ever
TIMEOUT = 900


def _run(settings, tool, *args, data=b""):
    command = shlex.split(settings.pg_exec)
    env = None
    command += [tool, "-U", settings.db_user]
    if not settings.pg_exec:
        command += ["-h", settings.db_host, "-p", str(settings.db_port)]
        env = os.environ | {"PGPASSWORD": settings.db_password.get_secret_value()}
    try:
        done = subprocess.run(
            [*command, *args], input=data, capture_output=True, env=env, timeout=TIMEOUT
        )
    except subprocess.TimeoutExpired:
        raise BackupError(f"{tool} took too long.") from None
    except OSError:
        raise BackupError(f"{tool} could not be started.") from None
    if done.returncode:
        # the tool's own message can quote data, so it is not passed on
        raise BackupError(f"{tool} failed.")
    return done.stdout


def dump(settings, snapshot):
    """The database as that snapshot sees it, without sign-in sessions and the backup record."""
    return _run(
        settings,
        "pg_dump",
        "-Fc",
        f"--snapshot={snapshot}",
        "--exclude-table-data=sessions",
        "--exclude-table-data=backup_runs",
        "-d",
        settings.db_name,
    )


def load(settings, content):
    """All of it or nothing."""
    _run(
        settings,
        "pg_restore",
        "--single-transaction",
        "--exit-on-error",
        "--no-owner",
        "-d",
        settings.db_name,
        data=content,
    )


def _sql(settings, statement):
    _run(settings, "psql", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-qc", statement)


def _checked(name):
    if not DATABASE_NAME.fullmatch(name):
        raise BackupError("Unusable database name.")
    return name


def create_database(settings, name):
    _sql(settings, f'create database "{_checked(name)}"')


def drop_database(settings, name):
    _sql(settings, f'drop database if exists "{_checked(name)}" with (force)')
