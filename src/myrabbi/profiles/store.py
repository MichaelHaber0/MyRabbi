"""Per-user profile persistence with export and erasure.

Backed by the per-user ``UserDataStore`` (cross-user reads are impossible by construction).
Values are passed through a ``Cipher`` before storage; the default ``PlainCipher`` is
refused outside tests by ``require_encryption``.
"""

from __future__ import annotations

from typing import Protocol

from myrabbi.errors import FailClosedError
from myrabbi.privacy import UserContext, UserDataStore
from myrabbi.profiles.model import Profile

_KEY = "profile.v1"


class Cipher(Protocol):
    encrypts: bool

    def encrypt(self, plaintext: str) -> str: ...
    def decrypt(self, token: str) -> str: ...


class PlainCipher:
    """NO encryption. Tests only."""

    encrypts = False

    def encrypt(self, plaintext: str) -> str:
        return plaintext

    def decrypt(self, token: str) -> str:
        return token


class ProfileStoreError(FailClosedError):
    """Profile storage precondition failed."""


class ProfileStore:
    def __init__(
        self, data: UserDataStore, cipher: Cipher, *, require_encryption: bool = True
    ) -> None:
        if require_encryption and not cipher.encrypts:
            raise ProfileStoreError("profiles must be encrypted at rest")
        self._data = data
        self._cipher = cipher

    def load(self, ctx: UserContext) -> Profile | None:
        raw = self._data.get(ctx, _KEY)
        return None if raw is None else Profile.model_validate_json(self._cipher.decrypt(raw))

    def save(self, ctx: UserContext, profile: Profile) -> None:
        cur = self.load(ctx)
        if cur is not None and profile.version <= cur.version:
            raise ProfileStoreError("profile version must increase")
        self._data.put(ctx, _KEY, self._cipher.encrypt(profile.model_dump_json()))

    def export(self, ctx: UserContext) -> str:
        """Everything stored about the user, as JSON they can take with them."""
        p = self.load(ctx)
        return "{}" if p is None else p.model_dump_json(indent=2)

    def erase(self, ctx: UserContext) -> int:
        return self._data.erase_user(ctx)
