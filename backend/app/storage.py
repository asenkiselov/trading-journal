"""Keeps files under the data folder, so another kind of store can replace this one (TD-006)."""

import hashlib
import os
import uuid
from datetime import UTC, datetime


class LocalStorage:
    def __init__(self, root):
        self.root = root

    def save(self, folder, content, suffix):
        """Return (name, content hash). A file is never overwritten."""
        directory = self.root
        for part in folder.split("/"):
            directory = directory / part
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.chmod(directory, 0o700)
        name = f"{folder}/{datetime.now(UTC):%Y%m%d-%H%M%S}-{uuid.uuid4().hex}{suffix}"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        with os.fdopen(os.open(self.root / name, flags, 0o600), "wb") as handle:
            handle.write(content)
        return name, hashlib.sha256(content).hexdigest()

    def read(self, name):
        return self._path(name).read_bytes()

    def delete(self, name):
        self._path(name).unlink(missing_ok=True)

    def _path(self, name):
        path = (self.root / name).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError("the file is outside the data folder")
        return path
