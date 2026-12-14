"""All settings come from environment variables or secret files."""

from pathlib import Path
from typing import Literal

from pydantic import SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings

REAL_DATABASE = "journal_real"


class SettingsError(Exception):
    pass


class Settings(BaseSettings):
    env_name: Literal["dev", "test", "real"]
    db_name: str
    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_user: str = "journal"
    db_password: SecretStr | None = None
    db_password_file: Path | None = None
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8000
    allowed_hosts: str = "127.0.0.1,localhost"
    static_dir: Path | None = None
    # web pages allowed to send changes, besides the app's own address
    allowed_origins: str = ""
    # must be on when the app is served over https
    cookie_secure: bool = False
    # where broker tokens come from: the Mac Keychain, or a folder of secret files
    keychain_account: str | None = None
    secrets_dir: Path | None = None
    # where encrypted backups go, and how to run PostgreSQL's tools (empty: directly)
    backup_dir: Path | None = None
    pg_exec: str = ""

    @model_validator(mode="after")
    def _check(self):
        if self.db_password is None and self.db_password_file is not None:
            self.db_password = SecretStr(self.db_password_file.read_text().strip())
        if self.db_password is None:
            raise ValueError("DB_PASSWORD or DB_PASSWORD_FILE is required")
        if self.db_name == REAL_DATABASE and self.env_name != "real":
            raise ValueError(f"only the real copy may use {REAL_DATABASE}")
        return self

    @classmethod
    def load(cls, **overrides):
        """Like Settings(), but errors name the settings and never show their values."""
        try:
            return cls(**overrides)
        except OSError:
            raise SettingsError("DB_PASSWORD_FILE cannot be read") from None
        except ValidationError as error:
            problems = []
            for item in error.errors(include_input=False, include_url=False):
                name = ".".join(str(part) for part in item["loc"]).upper()
                problems.append(f"{name}: {item['msg']}" if name else item["msg"])
            raise SettingsError("; ".join(problems)) from None
