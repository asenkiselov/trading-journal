"""Argon2id password hashing. Plain passwords are never stored or logged."""

from functools import cache

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

MIN_LENGTH = 12
MAX_LENGTH = 128
_hasher = PasswordHasher()


def hash_password(password):
    return _hasher.hash(password)


def verify(password_hash, password):
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, UnicodeEncodeError):
        return False


@cache
def dummy_hash():
    """Checked for unknown users, so they take as long as known ones."""
    return hash_password("no such user has this password")
