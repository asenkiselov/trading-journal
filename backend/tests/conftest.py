import os

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import make_engine
from app.main import create_app
from app.settings import Settings

ORIGIN = "http://127.0.0.1"


@pytest.fixture
def settings(tmp_path):
    return Settings(env_name="test", db_name="journal_test", db_password="pw", data_dir=tmp_path)


@pytest.fixture
def live_settings(tmp_path):
    if "DB_PASSWORD" not in os.environ:
        pytest.skip("no database configured")
    # the database name is fixed here, so tests can never empty another database
    return Settings(env_name="test", db_name="journal_test", data_dir=tmp_path)


@pytest.fixture
def alembic_config(live_settings):
    config = Config("alembic.ini")
    config.attributes["settings"] = live_settings
    return config


@pytest.fixture
def engine(live_settings, alembic_config):
    command.upgrade(alembic_config, "head")
    engine = make_engine(live_settings)
    with engine.begin() as connection:
        connection.execute(text("truncate users, sessions, backup_runs cascade"))
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine):
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(live_settings, engine):
    return TestClient(create_app(live_settings), base_url=ORIGIN, headers={"origin": ORIGIN})
