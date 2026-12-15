"""The only place that reads broker tokens and writes agent keys. Values are never logged or
put in errors, and never passed on a command line, where other programs could see them."""

import os
import re
import subprocess

SERVICE_PREFIX = "trading-journal-"
NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


class SecretError(Exception):
    pass


def _plain(value):
    # a value that a command line or a file could misread is refused, not quoted
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise SecretError("the value has characters that cannot be saved")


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

    def put(self, name, value):
        _check(name)
        _plain(value)
        # the account is written into a command, so only plain names are taken
        if not re.fullmatch(r"[A-Za-z0-9._@-]+", self.account or ""):
            raise SecretError("the Keychain account name has characters that are not allowed")
        # read from standard input, so the value is not in the list of running programs
        command = (
            f'add-generic-password -U -a "{self.account}" -s "{SERVICE_PREFIX + name}" -w {value}\n'
        )
        try:
            result = subprocess.run(
                ["security", "-i"], input=command, capture_output=True, text=True
            )
        except OSError:
            raise SecretError(f"secret '{name}' could not be saved in the Keychain") from None
        # the interactive mode can finish well after a failed command, so read it back
        if result.returncode != 0 or self.get(name) != value:
            raise SecretError(f"secret '{name}' could not be saved in the Keychain")

    def delete(self, name):
        _check(name)
        subprocess.run(
            [
                "security",
                "delete-generic-password",
                "-a",
                self.account,
                "-s",
                SERVICE_PREFIX + name,
            ],
            capture_output=True,
        )

    def item(self, name):
        return SERVICE_PREFIX + name


class FileStore:
    def __init__(self, folder):
        self.folder = folder

    def get(self, name):
        _check(name)
        try:
            return (self.folder / name).read_text().strip()
        except OSError:
            raise SecretError(f"secret '{name}' has no readable file") from None

    def put(self, name, value):
        _check(name)
        _plain(value)
        try:
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = self.folder / name
            path.unlink(missing_ok=True)
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            with os.fdopen(os.open(path, flags, 0o600), "w") as handle:
                handle.write(value)
        except OSError:
            raise SecretError(f"secret '{name}' could not be saved") from None

    def delete(self, name):
        _check(name)
        (self.folder / name).unlink(missing_ok=True)

    def item(self, name):
        return SERVICE_PREFIX + name


class NoStore:
    def put(self, name, value):
        raise SecretError("no secret source is configured, so nothing can be saved")

    def delete(self, name):
        pass

    def get(self, name):
        raise SecretError(f"no secret source is configured, so '{name}' is unavailable")


def from_settings(settings):
    if settings.keychain_account:
        return KeychainStore(settings.keychain_account)
    if settings.secrets_dir:
        return FileStore(settings.secrets_dir)
    return NoStore()
