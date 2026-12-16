"""Authenticated encryption at rest for profile data, with key rotation.

``cryptography``'s Fernet (AES-128-CBC + HMAC-SHA256, versioned token). ``MultiFernet`` encrypts
with the FIRST key and decrypts with any: rotate by prepending a new key, call
``rotate_token`` over stored values, then drop old keys.

LIMITATIONS (also in SECURITY.md): keys live in process memory and in whatever secret store the
operator uses (none is provisioned in Phase 1); the SQLite file's *names* (table/column layout and
hashed user ids) are not encrypted; this protects the database file at rest, not a compromised
running process.
"""

from __future__ import annotations

from collections.abc import Sequence

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from myrabbi.errors import FailClosedError


class CryptoError(FailClosedError):
    """Encryption or decryption failed; the caller must treat the data as unavailable."""


class FernetCipher:
    encrypts = True

    def __init__(self, keys: Sequence[bytes]) -> None:
        if not keys:
            raise CryptoError("at least one encryption key is required")
        try:
            self._multi = MultiFernet([Fernet(k) for k in keys])
        except (ValueError, TypeError) as exc:
            raise CryptoError("invalid encryption key (expected urlsafe-base64 32 bytes)") from exc

    @staticmethod
    def generate_key() -> bytes:
        return Fernet.generate_key()

    def encrypt(self, plaintext: str) -> str:
        return self._multi.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str) -> str:
        try:
            return self._multi.decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeError) as exc:
            raise CryptoError("cannot decrypt (wrong key, corrupt or tampered data)") from exc

    def rotate_token(self, token: str) -> str:
        """Re-encrypt ``token`` under the primary (first) key."""
        try:
            return self._multi.rotate(token.encode("ascii")).decode("ascii")
        except (InvalidToken, UnicodeError) as exc:
            raise CryptoError("cannot rotate (wrong key, corrupt or tampered data)") from exc
