"""Verifier identities, bound verification records and replay protection.

A verification record is meaningful only if (a) it was signed by a verifier *enrolled in
trusted configuration* for that layer, and (b) it is bound to the exact answer it was
made for: claim hash, evidence hash, user, profile version, corpus/constitution/policy
versions, generator identity and a single-use nonce. A model can emit any string it
likes, but it cannot produce a valid MAC, so "verifier X approved" in model output is
worthless. Records for another answer/user/profile fail the binding check; reuse of a
record fails the replay guard.

Limits (documented in SECURITY.md): keys live in the same process as the code that
signs; this stops model/prompt-level forgery and logic bugs, not an attacker with code
execution inside the process.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.errors import FailClosedError
from myrabbi.verification.layers import Layer, LayerVerdict


class VerificationBindingError(FailClosedError):
    """A verification record is forged, mismatched, expired or replayed."""


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(obj: Any) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


class VerifierKind(StrEnum):
    DETERMINISTIC = "deterministic"
    HUMAN = "human"  # recorded rabbinic review
    MODEL = "model"  # advisory only: may veto, can never approve


class VerificationBinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    claim_hash: str
    evidence_hash: str
    question_hash: str
    user_hash: str
    profile_version: str
    profile_hash: str
    corpus_version: str
    constitution_version: str
    authority_policy_version: str
    generator_id: str
    nonce: str = Field(min_length=16)
    issued_at: float
    ttl_seconds: int = 120

    def binding_digest(self) -> str:
        return digest(self.model_dump(mode="json"))

    def same_subject_as(self, other: VerificationBinding) -> bool:
        """Everything except nonce/time must match the authorizer's own view."""
        a = self.model_dump(mode="json", exclude={"nonce", "issued_at", "ttl_seconds"})
        b = other.model_dump(mode="json", exclude={"nonce", "issued_at", "ttl_seconds"})
        return a == b


class SignedVerdict(BaseModel):
    model_config = ConfigDict(frozen=True)

    verdict: LayerVerdict
    binding_digest: str
    mac: str


def _payload(v: LayerVerdict, binding_digest: str) -> bytes:
    return canonical({"v": v.model_dump(mode="json"), "b": binding_digest})


def _blob_mac(key: bytes, payload: bytes) -> str:
    return hmac.new(key, b"blob\n" + payload, hashlib.sha256).hexdigest()


@dataclass(frozen=True, slots=True)
class _Enrollment:
    kind: VerifierKind
    layers: frozenset[Layer]
    key: bytes


class SigningHandle:
    """Held only by the trusted checker object that was enrolled. Never serialised."""

    __slots__ = ("_key", "verifier_id")

    def __init__(self, verifier_id: str, key: bytes) -> None:
        self.verifier_id = verifier_id
        self._key = key

    def sign_blob(self, payload: bytes) -> str:
        return _blob_mac(self._key, payload)

    def sign(self, v: LayerVerdict, binding: VerificationBinding) -> SignedVerdict:
        if v.verifier_id != self.verifier_id:
            raise VerificationBindingError("verdict names a different verifier than the signer")
        bd = binding.binding_digest()
        mac = hmac.new(self._key, _payload(v, bd), hashlib.sha256).hexdigest()
        return SignedVerdict(verdict=v, binding_digest=bd, mac=mac)


class VerifierRegistry:
    """Trusted verifier identities. Populated from trusted config at startup only."""

    def __init__(self) -> None:
        self._enrolled: dict[str, _Enrollment] = {}

    def enroll(
        self, verifier_id: str, kind: VerifierKind, layers: frozenset[Layer], key: bytes
    ) -> SigningHandle:
        if verifier_id in self._enrolled:
            raise VerificationBindingError(f"verifier already enrolled: {verifier_id}")
        if len(key) < 32:
            raise VerificationBindingError("verifier key too short")
        self._enrolled[verifier_id] = _Enrollment(kind, layers, key)
        return SigningHandle(verifier_id, key)

    def verify_blob(self, verifier_id: str, kind: VerifierKind, payload: bytes, mac: str) -> bool:
        """Check a standalone attestation (e.g. a reviewer's approval of a library entry)."""
        e = self._enrolled.get(verifier_id)
        if e is None or e.kind is not kind:
            return False
        return hmac.compare_digest(_blob_mac(e.key, payload), mac)

    def kind_of(self, verifier_id: str) -> VerifierKind | None:
        e = self._enrolled.get(verifier_id)
        return e.kind if e else None

    def check(self, sv: SignedVerdict, expected_binding_digest: str) -> LayerVerdict:
        """Return the verdict iff identity, layer authority, MAC and binding all hold."""
        v = sv.verdict
        e = self._enrolled.get(v.verifier_id)
        if e is None:
            raise VerificationBindingError(f"unknown verifier identity: {v.verifier_id!r}")
        if v.layer not in e.layers:
            raise VerificationBindingError(
                f"verifier {v.verifier_id} is not enrolled for layer {v.layer.name}"
            )
        if sv.binding_digest != expected_binding_digest:
            raise VerificationBindingError("verification record is bound to a different answer")
        good = hmac.new(e.key, _payload(v, sv.binding_digest), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(good, sv.mac):
            raise VerificationBindingError("bad verification MAC (forged or altered record)")
        return v


class ReplayGuard:
    """Persistent single-use nonces. In-memory when ``path`` is None (tests)."""

    def __init__(self, path: Path | None = None) -> None:
        self.persistent = path is not None
        self._db = sqlite3.connect(str(path) if path else ":memory:")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS consumed (nonce TEXT PRIMARY KEY, at REAL NOT NULL)"
        )
        self._db.commit()

    def consume(self, nonce: str) -> bool:
        """True exactly once per nonce, across restarts when file-backed."""
        cur = self._db.execute(
            "INSERT OR IGNORE INTO consumed(nonce, at) VALUES (?, ?)", (nonce, time.time())
        )
        self._db.commit()
        return cur.rowcount == 1

    def close(self) -> None:
        self._db.close()
