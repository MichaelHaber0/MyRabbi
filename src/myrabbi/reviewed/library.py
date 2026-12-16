"""Versioned, scope-aware reviewed-answer library (replaces Phase 1 ``ApprovedAnswerLibrary``).

Fixes the Phase 1 collision flaw: entries were keyed by question fingerprint so a second
answer to the same question silently overwrote the first. Here:

* An answer is identified by ``(answer_id, version)``; many answers may share a question.
* ``add`` refuses to overwrite: same (id, version) with different content is an error; a new
  version must declare ``supersedes`` = the current latest.
* Eligibility is recomputed on EVERY lookup (never cached): current review state, reviewer
  signature + key not revoked + topic authorisation, revocations, suspending dissents,
  corpus and authority-policy versions, full-profile scope, circumstances, exceptions.
* If several entries are eligible and they are not textually identical, the result is
  CONFLICT (abstain/escalate). Declared ``conflicts_with`` pairs are CONFLICT as well.
* Question matching is exact (fingerprint). Structured matching is OFF unless the caller
  explicitly enables it after validating the matcher; ambiguous matches abstain.
* The library ships EMPTY. No entry is generated or auto-approved by any model.
"""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from myrabbi.authority.scope import ProfileSnapshot, ScopeStatus, match_scope
from myrabbi.authority.states import ReviewState
from myrabbi.errors import FailClosedError
from myrabbi.reviewed.directory import ReviewerDirectory
from myrabbi.reviewed.models import (
    DissentResolution,
    ReviewedAnswer,
    ReviewerDissent,
    Revocation,
    StructuredVariant,
)


class ReviewedLibraryError(FailClosedError):
    """A library record failed signature, authorisation, or immutability checks."""


class LookupStatus(StrEnum):
    NO_ENTRY = "no-entry"  # no reviewed answer exists for this question
    MATCH = "match"  # exactly one eligible entry
    NEEDS_INFO = "needs-info"  # an entry exists but profile/circumstances are incomplete
    NOT_APPLICABLE = "not-applicable"  # entries exist; scope/exception/policy rules them out
    INELIGIBLE = "ineligible"  # entries exist but revoked/suspended/stale/unauthorised
    CONFLICT = "conflict"  # several eligible entries disagree


class LookupOutcome(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    status: LookupStatus
    entry: ReviewedAnswer | None = None
    reasons: tuple[str, ...] = ()
    needs: tuple[str, ...] = ()
    candidates: tuple[str, ...] = ()  # "answer_id@version" considered (no user text)


class ReviewedAnswerLibrary:
    def __init__(
        self,
        directory: ReviewerDirectory,
        *,
        production: bool,
        allow_structured_matching: bool = False,
        store_path: Path | None = None,
    ) -> None:
        self._dir = directory
        self._production = production
        self._structured = allow_structured_matching
        self._entries: dict[tuple[str, int], ReviewedAnswer] = {}
        self._revocations: list[Revocation] = []
        self._dissents: dict[str, ReviewerDissent] = {}
        self._resolved: set[str] = set()
        self._store = store_path
        if store_path is not None and store_path.exists():
            self._load(store_path)

    # ---- writes (each verifies signature + authorisation; nothing is ever overwritten) ------

    def _check_signer(self, reviewer_id: str, topic: str, payload: bytes, sig: str) -> None:
        if not self._dir.verify(reviewer_id, payload, sig):
            raise ReviewedLibraryError("reviewer signature invalid, key revoked or not enrolled")
        if not self._dir.authorized_for(reviewer_id, topic):
            raise ReviewedLibraryError("reviewer is not authorised for this topic")

    def add(self, entry: ReviewedAnswer, *, _persist: bool = True) -> None:
        if entry.review_state is not ReviewState.RABBINIC_APPROVED:
            raise ReviewedLibraryError("entry is not RABBINIC_APPROVED")
        if entry.synthetic and self._production:
            raise ReviewedLibraryError("synthetic entries are refused in production mode")
        if self._dir.is_synthetic(entry.reviewer_id) and self._production:
            raise ReviewedLibraryError("synthetic reviewers cannot approve production content")
        self._check_signer(
            entry.reviewer_id, entry.scope.topic, entry.signing_payload(), entry.signature
        )
        key = (entry.answer_id, entry.version)
        existing = self._entries.get(key)
        if existing is not None:
            if existing == entry:
                return  # idempotent re-add
            raise ReviewedLibraryError(
                f"{entry.answer_id} v{entry.version} already exists; changes need a new version"
            )
        latest = self._latest_version(entry.answer_id)
        if entry.version != (latest + 1 if latest else 1):
            raise ReviewedLibraryError("versions must be consecutive starting at 1")
        if latest and entry.supersedes != latest:
            raise ReviewedLibraryError("a new version must declare supersedes = current latest")
        if not latest and entry.supersedes is not None:
            raise ReviewedLibraryError("first version cannot supersede anything")
        self._entries[key] = entry
        if _persist:
            self._append("answer", entry)

    def revoke(self, rev: Revocation, *, _persist: bool = True) -> None:
        versions = [v for (aid, v) in self._entries if aid == rev.answer_id]
        if not versions:
            raise ReviewedLibraryError("cannot revoke an unknown answer")
        topic = self._entries[(rev.answer_id, max(versions))].scope.topic
        if not self._dir.can_revoke(rev.reviewer_id):
            raise ReviewedLibraryError("reviewer may not revoke")
        self._check_signer(rev.reviewer_id, topic, rev.signing_payload(), rev.signature)
        self._revocations.append(rev)
        if _persist:
            self._append("revocation", rev)

    def record_dissent(self, d: ReviewerDissent, *, _persist: bool = True) -> None:
        e = self._entries.get((d.answer_id, d.version))
        if e is None:
            raise ReviewedLibraryError("dissent names an unknown answer version")
        self._check_signer(d.reviewer_id, e.scope.topic, d.signing_payload(), d.signature)
        self._dissents[d.dissent_id] = d
        if _persist:
            self._append("dissent", d)

    def resolve_dissent(self, r: DissentResolution, *, _persist: bool = True) -> None:
        d = self._dissents.get(r.dissent_id)
        if d is None:
            raise ReviewedLibraryError("unknown dissent")
        e = self._entries[(d.answer_id, d.version)]
        self._check_signer(r.reviewer_id, e.scope.topic, r.signing_payload(), r.signature)
        if r.reviewer_id == d.reviewer_id:
            raise ReviewedLibraryError("a dissenting reviewer cannot resolve their own dissent")
        self._resolved.add(r.dissent_id)
        if _persist:
            self._append("resolution", r)

    # ---- reads -------------------------------------------------------------------------------

    def _latest_version(self, answer_id: str) -> int:
        return max((v for (aid, v) in self._entries if aid == answer_id), default=0)

    def get(self, answer_id: str, version: int | None = None) -> ReviewedAnswer | None:
        v = version or self._latest_version(answer_id)
        return self._entries.get((answer_id, v))

    def __len__(self) -> int:
        return len(self._entries)

    def entries(self) -> tuple[ReviewedAnswer, ...]:
        """Every stored version, ordered by (answer_id, version). Read-only (for reviewer UIs)."""
        return tuple(sorted(self._entries.values(), key=lambda e: (e.answer_id, e.version)))

    def revocations(self) -> tuple[Revocation, ...]:
        """Every recorded revocation, in order. Read-only (for reviewer UIs)."""
        return tuple(self._revocations)

    def is_revoked(self, answer_id: str, version: int) -> bool:
        return any(
            r.answer_id == answer_id and (r.version is None or r.version == version)
            for r in self._revocations
        )

    def open_dissents(self, answer_id: str, version: int) -> tuple[str, ...]:
        return tuple(
            d.dissent_id
            for d in self._dissents.values()
            if d.answer_id == answer_id
            and d.version == version
            and d.dissent_id not in self._resolved
        )

    def _ineligibility(self, e: ReviewedAnswer, pins_corpus: str) -> tuple[str, ...]:
        """Reasons an entry cannot be used for ANYONE right now (re-evaluated each call)."""
        out: list[str] = []
        if e.version != self._latest_version(e.answer_id):
            out.append("SUPERSEDED")
        if self.is_revoked(e.answer_id, e.version):
            out.append("REVOKED")
        if e.review_state is not ReviewState.RABBINIC_APPROVED:
            out.append("REVIEW_STATE_NOT_APPROVED")
        if e.synthetic and self._production:
            out.append("SYNTHETIC_IN_PRODUCTION")
        if not self._dir.verify(e.reviewer_id, e.signing_payload(), e.signature):
            out.append("REVIEWER_SIGNATURE_OR_KEY_INVALID")
        elif not self._dir.authorized_for(e.reviewer_id, e.scope.topic):
            out.append("REVIEWER_NOT_AUTHORISED_FOR_TOPIC")
        if self.open_dissents(e.answer_id, e.version):
            out.append("OPEN_REVIEWER_DISSENT")
        if e.corpus_version != pins_corpus:
            out.append("CORPUS_VERSION_CHANGED")
        return tuple(out)

    def _matches_question(
        self, e: ReviewedAnswer, fingerprint: str, structured: StructuredVariant | None
    ) -> bool:
        if fingerprint in e.variants:
            return True
        return bool(
            self._structured and structured is not None and structured in e.structured_variants
        )

    def resolve(
        self,
        fingerprint: str,
        profile: ProfileSnapshot,
        *,
        corpus_version: str,
        policy_version: str,
        structured: StructuredVariant | None = None,
    ) -> LookupOutcome:
        considered = [
            e for e in self._entries.values() if self._matches_question(e, fingerprint, structured)
        ]
        if not considered:
            return LookupOutcome(status=LookupStatus.NO_ENTRY)
        ids = tuple(sorted(f"{e.answer_id}@{e.version}" for e in considered))

        matched: list[ReviewedAnswer] = []
        needs: list[str] = []
        reasons: list[str] = []
        ineligible = 0
        for e in considered:
            bad = self._ineligibility(e, corpus_version)
            if bad:
                # Older versions of a live answer are not interesting noise
                if bad != ("SUPERSEDED",):
                    ineligible += 1
                    reasons.extend(f"{e.answer_id}@{e.version}:{b}" for b in bad)
                continue
            sv = match_scope(e.scope, profile, policy_version=policy_version)
            if sv.status is ScopeStatus.MATCH:
                matched.append(e)
            elif sv.status in (ScopeStatus.INSUFFICIENT_PROFILE, ScopeStatus.CIRCUMSTANCE_MISSING):
                needs.extend(sv.needs)
                reasons.append(f"{e.answer_id}@{e.version}:{sv.status.value}")
            else:
                reasons.append(f"{e.answer_id}@{e.version}:{','.join(sv.reasons)}")

        if matched:
            texts = {e.text for e in matched}
            declared = any(
                a.answer_id in b.conflicts_with for a in matched for b in matched if a is not b
            )
            if (
                len(texts) > 1
                or declared
                or (needs and self._conflicts_with_pending(matched, considered))
            ):
                return LookupOutcome(
                    status=LookupStatus.CONFLICT,
                    reasons=("MULTIPLE_ELIGIBLE_ENTRIES_CONFLICT", *reasons),
                    candidates=ids,
                )
            return LookupOutcome(
                status=LookupStatus.MATCH,
                entry=matched[0],
                reasons=("SINGLE_ELIGIBLE_ENTRY",),
                candidates=ids,
            )
        if needs:
            return LookupOutcome(
                status=LookupStatus.NEEDS_INFO,
                reasons=tuple(reasons),
                needs=tuple(dict.fromkeys(needs)),
                candidates=ids,
            )
        status = (
            LookupStatus.INELIGIBLE
            if ineligible == len(considered)
            else LookupStatus.NOT_APPLICABLE
        )
        # superseded-only entries (all older versions) fall through to INELIGIBLE too
        return LookupOutcome(status=status, reasons=tuple(reasons), candidates=ids)

    @staticmethod
    def _conflicts_with_pending(
        matched: list[ReviewedAnswer], considered: list[ReviewedAnswer]
    ) -> bool:
        ids = {e.answer_id for e in matched}
        return any(
            (c.answer_id in m.conflicts_with or m.answer_id in c.conflicts_with)
            for c in considered
            if c.answer_id not in ids
            for m in matched
        )

    # ---- append-only persistence -------------------------------------------------------------

    def _append(self, kind: str, rec: BaseModel) -> None:
        if self._store is None:
            return
        self._store.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps({"kind": kind, "rec": rec.model_dump(mode="json")}, ensure_ascii=False)
        with self._store.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def _load(self, path: Path) -> None:
        """Replay the log, re-verifying every signature. Any bad record aborts the load."""
        for ln in path.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            obj = json.loads(ln)
            kind, rec = obj["kind"], obj["rec"]
            if kind == "answer":
                self.add(ReviewedAnswer.model_validate(rec), _persist=False)
            elif kind == "revocation":
                self.revoke(Revocation.model_validate(rec), _persist=False)
            elif kind == "dissent":
                self.record_dissent(ReviewerDissent.model_validate(rec), _persist=False)
            elif kind == "resolution":
                self.resolve_dissent(DissentResolution.model_validate(rec), _persist=False)
            else:
                raise ReviewedLibraryError(f"unknown record kind {kind!r}")
