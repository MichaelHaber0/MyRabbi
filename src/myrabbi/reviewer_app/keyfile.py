"""Reviewer key files: unlocking the reviewer's OWN private key with their passphrase.

Two formats are accepted:

* **v2 (recommended, created by this app's demo/keygen):** a JSON envelope. The Ed25519 seed is
  encrypted with AES-256-GCM under a key derived from the passphrase with ``hashlib.scrypt``
  (N >= 2**14, default 2**17). The KDF parameters are bound as authenticated data.
* **legacy PEM** written by ``ReviewerKey.save`` / ``scripts/reviewer_cli.py keygen`` (PKCS#8,
  loaded through the existing :meth:`ReviewerKey.load`). NOTE: that writer uses only 2048
  PBKDF2 rounds (see docs/REVIEWER_APP.md, "Known defects"), so a strong passphrase matters.

Wrong passphrase, tampering and malformed files all raise :class:`KeyUnlockError` with no detail
(fail closed, no oracle). The decrypted seed never leaves this module except inside a
:class:`ReviewerKey`.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from myrabbi.errors import FailClosedError
from myrabbi.reviewed import ReviewerKey

FORMAT_V2 = "myrabbi-reviewer-key-v2"
MIN_SCRYPT_N = 2**14
DEFAULT_SCRYPT_N = 2**17
MAX_SCRYPT_N = 2**20
SCRYPT_R = 8
SCRYPT_P = 1
MIN_PASSPHRASE_CHARS = 12
MAX_KEYFILE_BYTES = 8192


class KeyUnlockError(FailClosedError):
    """The key file could not be unlocked (wrong passphrase, corrupt file, unknown format)."""


def _derive(passphrase: bytes, salt: bytes, n: int) -> bytes:
    return hashlib.scrypt(
        passphrase, salt=salt, n=n, r=SCRYPT_R, p=SCRYPT_P, maxmem=256 * 1024 * 1024, dklen=32
    )


def _aad(n: int, salt: bytes) -> bytes:
    return f"{FORMAT_V2}|scrypt|{n}|{SCRYPT_R}|{SCRYPT_P}|".encode() + salt


def generate_v2(path: Path, passphrase: bytes, *, n: int = DEFAULT_SCRYPT_N) -> bytes:
    """Create a NEW key, write it encrypted to ``path`` (mode 0600) and return its PUBLIC bytes
    (what the operator enrols). Refuses to overwrite an existing file."""
    if len(passphrase) < MIN_PASSPHRASE_CHARS:
        raise ValueError("passphrase too short (min 12 characters)")
    if not MIN_SCRYPT_N <= n <= MAX_SCRYPT_N:
        raise ValueError("scrypt cost parameter out of range")
    private = Ed25519PrivateKey.generate()
    seed = private.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    salt, nonce = os.urandom(16), os.urandom(12)
    ct = AESGCM(_derive(passphrase, salt, n)).encrypt(nonce, seed, _aad(n, salt))
    doc = {
        "format": FORMAT_V2,
        "kdf": "scrypt",
        "n": n,
        "r": SCRYPT_R,
        "p": SCRYPT_P,
        "salt": base64.b64encode(salt).decode(),
        "nonce": base64.b64encode(nonce).decode(),
        "ct": base64.b64encode(ct).decode(),
    }
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(doc, indent=2) + "\n")
    return ReviewerKey(private).public_bytes()


def load_key(path: Path, passphrase: bytes) -> ReviewerKey:
    """Unlock the key at ``path``. Only :class:`KeyUnlockError` escapes."""
    try:
        if path.stat().st_size > MAX_KEYFILE_BYTES:
            raise KeyUnlockError("key file too large")
        raw = path.read_bytes()
        if raw.lstrip().startswith(b"{"):
            return _load_v2(raw, passphrase)
        return ReviewerKey.load(path, passphrase)  # legacy PEM through the existing code path
    except KeyUnlockError:
        raise
    except Exception as exc:  # wrong passphrase, corrupt data, I/O: one undifferentiated failure
        raise KeyUnlockError("key could not be unlocked") from exc


def _load_v2(raw: bytes, passphrase: bytes) -> ReviewerKey:
    doc = json.loads(raw)
    if doc.get("format") != FORMAT_V2 or doc.get("kdf") != "scrypt":
        raise KeyUnlockError("unknown key format")
    n, r, p = int(doc["n"]), int(doc["r"]), int(doc["p"])
    if not MIN_SCRYPT_N <= n <= MAX_SCRYPT_N or (r, p) != (SCRYPT_R, SCRYPT_P):
        raise KeyUnlockError("key derivation parameters out of range")
    salt = base64.b64decode(doc["salt"], validate=True)
    nonce = base64.b64decode(doc["nonce"], validate=True)
    ct = base64.b64decode(doc["ct"], validate=True)
    try:
        seed = AESGCM(_derive(passphrase, salt, n)).decrypt(nonce, ct, _aad(n, salt))
    except InvalidTag as exc:
        raise KeyUnlockError("key could not be unlocked") from exc
    return ReviewerKey(Ed25519PrivateKey.from_private_bytes(seed))
