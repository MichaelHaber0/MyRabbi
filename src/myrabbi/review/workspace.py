"""ReviewWorkspace: read sources, compare editions, author a scoped answer, sign decisions.

Everything that changes state is a SIGNED record verified against the ReviewerDirectory; the
workspace refuses to act without a private key. Disagreements between reviewers are recorded,
not resolved automatically.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Iterable
from pathlib import Path

from myrabbi.authority.scope import ScopeSpec
from myrabbi.authority.states import ReviewState
from myrabbi.citations import Citation
from myrabbi.errors import FailClosedError
from myrabbi.retrieval.engine import Comparison, Hit, Retriever
from myrabbi.review.models import CandidatePackage, DecisionKind, ReviewDecision
from myrabbi.reviewed import (
    DissentResolution,
    PinnedEvidence,
    ReviewedAnswer,
    ReviewedAnswerLibrary,
    ReviewerDirectory,
    ReviewerDissent,
    ReviewerKey,
    Revocation,
)
from myrabbi.sources.models import sha256_text


class ReviewWorkspaceError(FailClosedError):
    """Review action refused."""


def load_directory(path: Path, *, production: bool) -> ReviewerDirectory:
    """Load enrolled PUBLIC keys. File format: {"reviewers":[{id, public_key_b64, topics[],
    synthetic, can_revoke}], "revoked":[{"id": "...", "reason": "...", "at": <epoch seconds>}]}.
    Editing this file is a trusted-configuration (operator) action. A revoked key stays listed
    so that its history remains readable, but it can never again verify or authorise."""
    d = ReviewerDirectory(production=production)
    data = json.loads(path.read_text(encoding="utf-8"))
    for r in data.get("reviewers", []):
        d.enroll(
            r["id"],
            base64.b64decode(r["public_key_b64"]),
            topics=frozenset(r["topics"]),
            synthetic=bool(r.get("synthetic", False)),
            can_revoke=bool(r.get("can_revoke", True)),
        )
    for rv in data.get("revoked", []):
        d.revoke_key(rv["id"], reason=str(rv.get("reason", "revoked")), at=rv.get("at"))
    return d


class ReviewWorkspace:
    def __init__(
        self,
        *,
        directory: ReviewerDirectory,
        library: ReviewedAnswerLibrary,
        retriever: Retriever,
        decisions_path: Path,
        corpus_version: str,
    ) -> None:
        self._dir, self._lib, self._r = directory, library, retriever
        self._path, self._corpus = decisions_path, corpus_version
        self._decisions: list[ReviewDecision] = []
        if decisions_path.exists():
            for line in decisions_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    d = ReviewDecision.model_validate_json(line)
                    self._check_decision(d, history=True)  # revoked keys: keep the record
                    self._decisions.append(d)

    # ---- reading --------------------------------------------------------------------------

    @staticmethod
    def load_candidates(folder: Path) -> list[CandidatePackage]:
        return [
            CandidatePackage.model_validate_json(p.read_text(encoding="utf-8"))
            for p in sorted(folder.glob("*.json"))
        ]

    def queue(self, candidates: Iterable[CandidatePackage]) -> list[CandidatePackage]:
        """Candidates with no approve/reject decision yet (request-research stays queued)."""
        closed = {
            d.candidate_id
            for d in self._decisions
            if d.kind in (DecisionKind.APPROVE, DecisionKind.REJECT)
        }
        return [c for c in candidates if c.candidate_id not in closed]

    def read_source(self, ref: str) -> list[Hit]:
        """Exact stored text of every (non-held) edition at ``ref``."""
        return self._r.lookup_ref(ref)

    def compare_editions(self, ref: str) -> Comparison:
        return self._r.compare_editions(ref)

    def decisions_for(self, candidate_id: str) -> list[ReviewDecision]:
        return [d for d in self._decisions if d.candidate_id == candidate_id]

    def disagreements(self, candidate_id: str) -> list[ReviewDecision]:
        """Reviewer decisions that conflict (approve vs reject) on one candidate."""
        ds = [
            d
            for d in self.decisions_for(candidate_id)
            if d.kind in (DecisionKind.APPROVE, DecisionKind.REJECT)
        ]
        kinds = {d.kind for d in ds}
        return ds if len(kinds) > 1 else []

    # ---- authoring ------------------------------------------------------------------------

    def build_answer(
        self,
        *,
        answer_id: str,
        version: int,
        canonical_question: str,
        variants: frozenset[str],
        text: str,
        scope: ScopeSpec,
        evidence: Iterable[tuple[str, str, str]],  # (ref, version_title, exact quote)
        reviewer_id: str,
        review_date: str,
        supersedes: int | None = None,
        conflicts_with: frozenset[str] = frozenset(),
        synthetic: bool = False,
    ) -> ReviewedAnswer:
        """Assemble an UNSIGNED answer. Evidence quotes must be exact substrings of the stored
        text; the pinned hash is of the quote itself."""
        pinned: list[PinnedEvidence] = []
        for ref, vt, quote in evidence:
            hits = [h for h in self._r.lookup_ref(ref) if h.version_title == vt]
            if not hits or quote not in hits[0].text:
                raise ReviewWorkspaceError(f"evidence quote not found verbatim at {ref} ({vt})")
            pinned.append(
                PinnedEvidence(
                    citation=Citation(ref=ref, version_title=vt, quote=quote),
                    slice_sha256=sha256_text(quote),
                )
            )
        if not pinned:
            raise ReviewWorkspaceError("at least one evidence span is required")
        return ReviewedAnswer(
            answer_id=answer_id,
            version=version,
            supersedes=supersedes,
            canonical_question=canonical_question,
            variants=variants,
            text=text,
            evidence=tuple(pinned),
            scope=scope,
            conflicts_with=conflicts_with,
            corpus_version=self._corpus,
            review_state=ReviewState.RABBINIC_APPROVED,
            review_date=review_date,
            reviewer_id=reviewer_id,
            synthetic=synthetic,
        )

    def approve(
        self, candidate_id: str, answer: ReviewedAnswer, key: ReviewerKey, *, reason: str = ""
    ) -> ReviewedAnswer:
        signed = answer.model_copy(update={"signature": key.sign(answer.signing_payload())})
        self._lib.add(signed)  # verifies reviewer, topic authority and signature
        self._decide(
            candidate_id,
            DecisionKind.APPROVE,
            answer.reviewer_id,
            key,
            reason,
            answer.answer_id,
            answer.version,
            answer.review_date,
        )
        return signed

    def reject(
        self, candidate_id: str, reviewer_id: str, key: ReviewerKey, reason: str, at: str
    ) -> None:
        self._decide(candidate_id, DecisionKind.REJECT, reviewer_id, key, reason, None, None, at)

    def request_research(
        self, candidate_id: str, reviewer_id: str, key: ReviewerKey, note: str, at: str
    ) -> None:
        self._decide(
            candidate_id, DecisionKind.REQUEST_RESEARCH, reviewer_id, key, note, None, None, at
        )

    def revoke(
        self,
        answer_id: str,
        version: int | None,
        reviewer_id: str,
        key: ReviewerKey,
        reason: str,
        at: str,
    ) -> Revocation:
        r = Revocation(
            answer_id=answer_id, version=version, reason=reason, reviewer_id=reviewer_id, at=at
        )
        r = r.model_copy(update={"signature": key.sign(r.signing_payload())})
        self._lib.revoke(r)
        return r

    def dissent(
        self,
        dissent_id: str,
        answer_id: str,
        version: int,
        reviewer_id: str,
        key: ReviewerKey,
        note: str,
        at: str,
    ) -> ReviewerDissent:
        d = ReviewerDissent(
            dissent_id=dissent_id,
            answer_id=answer_id,
            version=version,
            reviewer_id=reviewer_id,
            note=note,
            at=at,
        )
        d = d.model_copy(update={"signature": key.sign(d.signing_payload())})
        self._lib.record_dissent(d)
        return d

    def resolve_dissent(
        self, dissent_id: str, reviewer_id: str, key: ReviewerKey, outcome: str, at: str
    ) -> DissentResolution:
        r = DissentResolution(
            dissent_id=dissent_id, reviewer_id=reviewer_id, outcome=outcome, at=at
        )
        r = r.model_copy(update={"signature": key.sign(r.signing_payload())})
        self._lib.resolve_dissent(r)
        return r

    # ---- internals --------------------------------------------------------------------------

    def _decide(
        self,
        candidate_id: str,
        kind: DecisionKind,
        reviewer_id: str,
        key: ReviewerKey,
        reason: str,
        answer_id: str | None,
        version: int | None,
        at: str,
    ) -> ReviewDecision:
        n = len(self._decisions) + 1
        d = ReviewDecision(
            decision_id=f"dec-{n}",
            candidate_id=candidate_id,
            kind=kind,
            reviewer_id=reviewer_id,
            at=at,
            reason=reason,
            answer_id=answer_id,
            answer_version=version,
        )
        d = d.model_copy(update={"signature": key.sign(d.signing_payload())})
        self._check_decision(d)
        self._decisions.append(d)
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(d.model_dump_json() + "\n")
        return d

    def _check_decision(self, d: ReviewDecision, *, history: bool = False) -> None:
        if not self._dir.verify(
            d.reviewer_id, d.signing_payload(), d.signature, allow_revoked=history
        ):
            raise ReviewWorkspaceError(
                "decision signature invalid or reviewer not enrolled/revoked"
            )
