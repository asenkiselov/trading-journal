"""Phase 10c Task 1: migration 0015 goes down one step and up again."""

from alembic import command
from sqlalchemy import inspect


def test_0015_down_and_up(engine, alembic_config):
    command.downgrade(alembic_config, "0014")
    assert "price_bars" not in inspect(engine).get_table_names()
    command.upgrade(alembic_config, "head")
    assert "price_bars" in inspect(engine).get_table_names()
