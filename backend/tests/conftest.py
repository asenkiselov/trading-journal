import pytest

from app.settings import Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(env_name="test", db_name="journal_test", db_password="pw", data_dir=tmp_path)
