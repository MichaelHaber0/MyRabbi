"""Reviewed passage roles (question / answer / rejected opinion / conclusion ...).

A role is a claim about how a passage functions in a discussion; it is interpretive. Only a
role signed by an authorised human reviewer is honoured, and it is re-verified on every read.
"""

from __future__ import annotations

from myrabbi.errors import FailClosedError
from myrabbi.research.model import PassageRole
from myrabbi.reviewed.directory import ReviewerDirectory

_MODEL_PREFIXES = ("model/", "ai/", "llm/", "bot/")


class RoleError(FailClosedError):
    """Role annotation rejected."""


def role_signing_payload(
    ref: str, version_title: str, slice_sha256: str, role: PassageRole
) -> bytes:
    return f"myrabbi/passage-role/v1\n{ref}\n{version_title}\n{slice_sha256}\n{role.value}".encode()


class RoleBook:
    def __init__(self, directory: ReviewerDirectory, *, topic: str = "gemara-structure") -> None:
        self._dir = directory
        self._topic = topic
        self._entries: dict[tuple[str, str, str], tuple[PassageRole, str, str]] = {}

    def add(
        self,
        ref: str,
        version_title: str,
        slice_sha256: str,
        role: PassageRole,
        reviewer_id: str,
        signature: str,
    ) -> None:
        if reviewer_id.lower().startswith(_MODEL_PREFIXES):
            raise RoleError("a model identity cannot assign roles")
        if role is PassageRole.UNCLASSIFIED:
            raise RoleError("UNCLASSIFIED is the default; nothing to record")
        if not self._dir.authorized_for(reviewer_id, self._topic):
            raise RoleError("reviewer not authorised for passage roles")
        if not self._dir.verify(
            reviewer_id, role_signing_payload(ref, version_title, slice_sha256, role), signature
        ):
            raise RoleError("invalid role signature")
        key = (ref, version_title, slice_sha256)
        if key in self._entries and self._entries[key][0] is not role:
            raise RoleError("conflicting role already recorded; needs reviewer resolution")
        self._entries[key] = (role, reviewer_id, signature)

    def role_of(self, ref: str, version_title: str, slice_sha256: str) -> PassageRole:
        """Reviewed role re-verified now; UNCLASSIFIED if absent, text altered, or key revoked."""
        e = self._entries.get((ref, version_title, slice_sha256))
        if e is None:
            return PassageRole.UNCLASSIFIED
        role, rid, sig = e
        if self._dir.authorized_for(rid, self._topic) and self._dir.verify(
            rid, role_signing_payload(ref, version_title, slice_sha256, role), sig
        ):
            return role
        return PassageRole.UNCLASSIFIED
