"""API-P0-016, D-030: accounts, sessions and an owner on every record."""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.backup import models as backup_models  # noqa: F401 - registers the table
from app.models import Base, User


def test_every_table_but_users_has_an_owner():
    missing = [t.name for t in Base.metadata.sorted_tables if "owner_id" not in t.columns]
    # backup_runs is about this installation, not about anyone's records
    assert sorted(missing) == ["backup_runs", "users"]


def test_instants_keep_their_time_zone():
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            if column.name.endswith(("_at", "_until")):
                assert column.type.timezone, f"{table.name}.{column.name}"


def test_usernames_are_unique_ignoring_case(db):
    db.add_all([User(username="Ann", password_hash="x"), User(username="ann", password_hash="x")])
    with pytest.raises(IntegrityError):
        db.commit()


def test_migration_goes_down_and_up(engine, alembic_config):
    command.downgrade(alembic_config, "base")
    assert "users" not in inspect(engine).get_table_names()
    command.upgrade(alembic_config, "head")
    assert {"users", "sessions"} <= set(inspect(engine).get_table_names())


def test_migrations_match_the_models(engine):
    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        assert compare_metadata(context, Base.metadata) == []


def test_accounts_that_already_exist_get_the_lists(engine, alembic_config):
    command.downgrade(alembic_config, "0004")
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into users (id, username, password_hash) "
                "values (gen_random_uuid(), 'old', 'x')"
            )
        )
    command.upgrade(alembic_config, "head")
    with engine.connect() as connection:
        for table in ("exit_reasons", "mistake_tags"):
            assert connection.scalar(text(f"select count(*) from {table}")) == 4
