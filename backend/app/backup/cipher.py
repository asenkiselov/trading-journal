"""The backup file format: a header, then chunks sealed with AES-256-GCM.

A new salt, and so a new key, for every file. A chunk's number and whether it is the
last are part of its nonce, so chunks cannot be moved, repeated or left out.
"""

import io
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from app.backup.errors import BackupError

MAGIC = b"TRADING-JOURNAL-BACKUP 1\n"
SALT = 16
CHUNK = 1024 * 1024
TAG = 16
WRONG = "The passphrase is wrong, or the file is damaged."


def _key(passphrase, salt):
    return AESGCM(Scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(passphrase.encode()))


def _nonce(number, last):
    return number.to_bytes(11, "big") + (b"\x01" if last else b"\x00")


class EncryptWriter(io.RawIOBase):
    def __init__(self, out, passphrase):
        super().__init__()
        salt = os.urandom(SALT)
        self.out, self.key = out, _key(passphrase, salt)
        self.header = MAGIC + salt
        self.held, self.number, self.sealed = bytearray(), 0, False
        out.write(self.header)

    def writable(self):
        return True

    def write(self, data):
        self.held += data
        # one chunk is kept back, as only closing tells which is the last
        while len(self.held) > CHUNK:
            self._seal(bytes(self.held[:CHUNK]), last=False)
            del self.held[:CHUNK]
        return len(data)

    def _seal(self, piece, last):
        sealed = self.key.encrypt(_nonce(self.number, last), piece, self.header)
        self.out.write(len(sealed).to_bytes(4, "big") + sealed)
        self.number += 1

    def close(self):
        if not self.sealed and not self.closed:
            self.sealed = True
            self._seal(bytes(self.held), last=True)
        super().close()


class DecryptReader(io.RawIOBase):
    def __init__(self, source, passphrase):
        super().__init__()
        self.source = source
        self.header = source.read(len(MAGIC) + SALT)
        if len(self.header) != len(MAGIC) + SALT or not self.header.startswith(MAGIC):
            raise BackupError("This is not a journal backup.")
        self.key = _key(passphrase, self.header[len(MAGIC) :])
        self.held, self.number, self.done = bytearray(), 0, False

    def readable(self):
        return True

    def read(self, size=-1):
        while not self.done and (size < 0 or len(self.held) < size):
            self._open()
        size = len(self.held) if size < 0 else size
        piece = bytes(self.held[:size])
        del self.held[:size]
        return piece

    def _open(self):
        length = int.from_bytes(self.source.read(4), "big")
        if not TAG <= length <= CHUNK + TAG:
            raise BackupError(WRONG)
        sealed = self.source.read(length)
        for last in (False, True):
            try:
                piece = self.key.decrypt(_nonce(self.number, last), sealed, self.header)
            except InvalidTag:
                continue
            self.held += piece
            self.number += 1
            self.done = last
            return
        raise BackupError(WRONG)

    def finish(self):
        """Check the rest of the file, up to a last chunk with nothing after it."""
        while not self.done:
            self._open()
            self.held.clear()
        if self.source.read(1):
            raise BackupError(WRONG)
