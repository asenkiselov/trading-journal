"""SYNC-P0-018: only the passphrase opens a backup, and any damage is noticed."""

import io

import pytest

from app.backup import cipher
from app.backup.errors import BackupError

from .conftest import PASSPHRASE

CONTENT = bytes(range(256)) * 40  # several chunks when the chunk is small


@pytest.fixture(autouse=True)
def small_chunks(monkeypatch):
    monkeypatch.setattr(cipher, "CHUNK", 1000)


def sealed(content=CONTENT):
    out = io.BytesIO()
    writer = cipher.EncryptWriter(out, PASSPHRASE)
    for start in range(0, len(content), 777):
        writer.write(content[start : start + 777])
    writer.close()
    return out.getvalue()


def opened(data, passphrase=PASSPHRASE):
    reader = cipher.DecryptReader(io.BytesIO(data), passphrase)
    content = reader.read(-1)
    reader.finish()
    return content


@pytest.mark.parametrize("size", [0, 1, 999, 1000, 1001, len(CONTENT)])
def test_comes_back_as_it_was(size):
    assert opened(sealed(CONTENT[:size])) == CONTENT[:size]


def test_nothing_readable_is_left_in_it():
    data = sealed(b"secret words " * 100)
    assert data.startswith(cipher.MAGIC) and b"secret words" not in data
    assert sealed()[len(cipher.MAGIC) :] != sealed()[len(cipher.MAGIC) :]  # a new salt each time


def chunks(data):
    start = len(cipher.MAGIC) + cipher.SALT
    found = []
    while start < len(data):
        length = int.from_bytes(data[start : start + 4], "big")
        found.append(data[start : start + 4 + length])
        start += 4 + length
    return data[: len(cipher.MAGIC) + cipher.SALT], found


def test_damage_is_refused():
    data = sealed()
    header, parts = chunks(data)
    flipped = bytearray(data)
    flipped[len(data) // 2] ^= 1
    damaged = [
        bytes(flipped),
        header + b"".join(parts[:-1]),  # cut off at a chunk
        data[:-3],
        header + b"".join([parts[1], parts[0], *parts[2:]]),
        header + b"".join(parts[1:]),
        data + parts[-1],
        b"something else" + data,
        header,
    ]
    for broken in damaged:
        with pytest.raises(BackupError):
            opened(broken)
    with pytest.raises(BackupError):
        opened(data, "another passphrase")
