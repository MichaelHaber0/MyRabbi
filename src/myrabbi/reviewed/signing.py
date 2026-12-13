"""Reviewer-side signing keys. Used by the local reviewer tool, NOT by the server pipeline.

The private key is stored encrypted with a passphrase the reviewer chooses. Nothing here can
run inside the message pipeline; the server holds only public keys (``ReviewerDirectory``).
"""

from __future__ import annotations

import base64
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class ReviewerKey:
    def __init__(self, private: Ed25519PrivateKey) -> None:
        self._private = private

    @classmethod
    def generate(cls) -> ReviewerKey:
        return cls(Ed25519PrivateKey.generate())

    @classmethod
    def load(cls, path: Path, passphrase: bytes) -> ReviewerKey:
        key = serialization.load_pem_private_key(path.read_bytes(), password=passphrase)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError("not an Ed25519 key")
        return cls(key)

    def save(self, path: Path, passphrase: bytes) -> None:
        if len(passphrase) < 12:
            raise ValueError("passphrase too short (min 12 characters)")
        pem = self._private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(passphrase),
        )
        path.write_bytes(pem)
        path.chmod(0o600)

    def public_bytes(self) -> bytes:
        return self._private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

    def sign(self, payload: bytes) -> str:
        return base64.b64encode(self._private.sign(payload)).decode()
