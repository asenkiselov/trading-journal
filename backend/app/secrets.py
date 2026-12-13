"""The only place that reads broker tokens. Values are never logged or put in errors."""

import re
import subprocess

SERVICE_PREFIX = "trading-journal-"
NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


class SecretError(Exception):
    pass


def _check(name):
    if not NAME.fullmatch(name):
        raise SecretError("invalid secret name")


class KeychainStore:
    def __init__(self, account):
        self.account = account

    def get(self, name):
        _check(name)
        result = subprocess.run(
            [
                "security",
                "find-generic-password",
                "-a",
                self.account,
                "-s",
                SERVICE_PREFIX + name,
                "-w",
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0 or not result.stdout.strip():
            raise SecretError(f"secret '{name}' is not in the Keychain")
        return result.stdout.strip()


class FileStore:
    def __init__(self, folder):
        self.folder = folder

    def get(self, name):
        _check(name)
        try:
            return (self.folder / name).read_text().strip()
        except OSError:
            raise SecretError(f"secret '{name}' has no readable file") from None


class NoStore:
    def get(self, name):
        raise SecretError(f"no secret source is configured, so '{name}' is unavailable")


def from_settings(settings):
    if settings.keychain_account:
        return KeychainStore(settings.keychain_account)
    if settings.secrets_dir:
        return FileStore(settings.secrets_dir)
    return NoStore()
