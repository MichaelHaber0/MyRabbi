"""Reviewer identities: public keys only, with topic authorisation and revocation.

* A human reviewer signs with an **Ed25519 private key that never reaches this process**; the
  server enrols only the PUBLIC key. A compromised server therefore cannot mint approvals.
* Enrolment is a trusted-configuration action (an operator/founder decision), never something a
  model or a message can trigger. ``synthetic`` identities exist for tests/fixtures and are
  refused in production mode - they can never authorise production content.
* A reviewer is authorised for specific topics (``"*"`` = all, intended for a reviewing board
  lead). Revoking a key makes every approval signed by it ineligible until re-reviewed.
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from myrabbi.errors import FailClosedError

MODEL_ID_PREFIXES = ("model/", "ai/", "llm/", "bot/")


def is_model_identity(reviewer_id: str) -> bool:
    """A model/bot identity can never be a reviewer (case- and whitespace-insensitive)."""
    return reviewer_id.strip().casefold().startswith(MODEL_ID_PREFIXES)


class ReviewerDirectoryError(FailClosedError):
    """Enrolment/revocation misuse (duplicate id, bad key, synthetic in production)."""


@dataclass(slots=True)
class _Reviewer:
    reviewer_id: str
    public_key: bytes
    topics: frozenset[str]
    synthetic: bool
    can_revoke: bool
    revoked_at: float | None = None
    revoke_reason: str = ""
    enrolled_at: float = field(default_factory=time.time)


class ReviewerDirectory:
    def __init__(self, *, production: bool) -> None:
        self._production = production
        self._by_id: dict[str, _Reviewer] = {}

    @property
    def production(self) -> bool:
        return self._production

    def enroll(
        self,
        reviewer_id: str,
        public_key: bytes,
        *,
        topics: frozenset[str],
        synthetic: bool = False,
        can_revoke: bool = True,
    ) -> None:
        if is_model_identity(reviewer_id):
            raise ReviewerDirectoryError("a model identity cannot be enrolled as a reviewer")
        if reviewer_id in self._by_id:
            raise ReviewerDirectoryError(f"reviewer already enrolled: {reviewer_id}")
        if synthetic and self._production:
            raise ReviewerDirectoryError("synthetic reviewers are refused in production mode")
        if not topics:
            raise ReviewerDirectoryError("a reviewer must be authorised for at least one topic")
        try:
            Ed25519PublicKey.from_public_bytes(public_key)
        except Exception as exc:
            raise ReviewerDirectoryError("invalid Ed25519 public key") from exc
        self._by_id[reviewer_id] = _Reviewer(reviewer_id, public_key, topics, synthetic, can_revoke)

    def revoke_key(self, reviewer_id: str, *, reason: str, at: float | None = None) -> None:
        r = self._by_id.get(reviewer_id)
        if r is None:
            raise ReviewerDirectoryError("unknown reviewer")
        r.revoked_at = at if at is not None else time.time()
        r.revoke_reason = reason[:200]

    def is_enrolled(self, reviewer_id: str) -> bool:
        return reviewer_id in self._by_id

    def is_revoked(self, reviewer_id: str) -> bool:
        r = self._by_id.get(reviewer_id)
        return r is None or r.revoked_at is not None

    def is_synthetic(self, reviewer_id: str) -> bool:
        r = self._by_id.get(reviewer_id)
        return bool(r and r.synthetic)

    def authorized_for(self, reviewer_id: str, topic: str) -> bool:
        r = self._by_id.get(reviewer_id)
        if is_model_identity(reviewer_id):
            return False
        return bool(r and r.revoked_at is None and ("*" in r.topics or topic in r.topics))

    def can_revoke(self, reviewer_id: str) -> bool:
        r = self._by_id.get(reviewer_id)
        return bool(r and r.revoked_at is None and r.can_revoke)

    def verify(
        self, reviewer_id: str, payload: bytes, signature_b64: str, *, allow_revoked: bool = False
    ) -> bool:
        """True iff the reviewer is enrolled, NOT revoked, and the Ed25519 signature is valid.
        ``allow_revoked`` is for auditing HISTORY only (never for authorising anything)."""
        r = self._by_id.get(reviewer_id)
        if r is None or is_model_identity(reviewer_id):
            return False
        if r.revoked_at is not None and not allow_revoked:
            return False
        if r.synthetic and self._production:
            return False
        try:
            sig = base64.b64decode(signature_b64.encode(), validate=True)
            Ed25519PublicKey.from_public_bytes(r.public_key).verify(sig, payload)
        except (InvalidSignature, ValueError):
            return False
        return True

    def ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._by_id))
