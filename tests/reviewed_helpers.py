"""Builders for SYNTHETIC reviewers and reviewed answers (never real approvals)."""

from __future__ import annotations

from typing import Any

from myrabbi.authority.scope import ScopeSpec
from myrabbi.authority.states import ReviewState
from myrabbi.citations import Citation
from myrabbi.pipeline.processor import question_fingerprint
from myrabbi.reviewed import (
    PinnedEvidence,
    ReviewedAnswer,
    ReviewerDirectory,
    ReviewerDissent,
    ReviewerKey,
    Revocation,
)
from myrabbi.sources.models import sha256_text
from tests.conftest import PINS

ED = "Synthetic Edition"
RULE = "synthetic rule: the widget is permitted on weekdays"
DATE = "2026-12-01"


def enroll(
    directory: ReviewerDirectory,
    reviewer_id: str,
    *,
    topics: frozenset[str] = frozenset({"*"}),
    synthetic: bool = True,
    can_revoke: bool = True,
) -> ReviewerKey:
    key = ReviewerKey.generate()
    directory.enroll(
        reviewer_id, key.public_bytes(), topics=topics, synthetic=synthetic, can_revoke=can_revoke
    )
    return key


def scope(**kw: Any) -> ScopeSpec:
    base: dict[str, Any] = {
        "topic": "synthetic-topic",
        "primary_authorities": frozenset({"synthetic-posek-a"}),
        "authority_policy_version": PINS.authority_policy_version,
    }
    base.update(kw)
    return ScopeSpec(**base)


def entry(
    key: ReviewerKey,
    reviewer_id: str,
    *,
    answer_id: str = "ans-1",
    version: int = 1,
    supersedes: int | None = None,
    text: str = "Reviewed synthetic answer.",
    question: str = "reviewed question one",
    sc: ScopeSpec | None = None,
    evidence_text: str = RULE,
    ref: str = "TestFixture Law 1:1",
    **kw: Any,
) -> ReviewedAnswer:
    base: dict[str, Any] = {
        "answer_id": answer_id,
        "version": version,
        "supersedes": supersedes,
        "canonical_question": question,
        "variants": frozenset({question_fingerprint(question)}),
        "text": text,
        "evidence": (
            PinnedEvidence(
                citation=Citation(ref=ref, version_title=ED, quote=evidence_text),
                slice_sha256=sha256_text(evidence_text),
            ),
        ),
        "scope": sc or scope(),
        "corpus_version": PINS.corpus_version,
        "review_state": ReviewState.RABBINIC_APPROVED,
        "review_date": DATE,
        "reviewer_id": reviewer_id,
        "synthetic": True,
    }
    base.update(kw)
    e = ReviewedAnswer(**base)
    return e.model_copy(update={"signature": key.sign(e.signing_payload())})


def revocation(
    key: ReviewerKey, reviewer_id: str, answer_id: str = "ans-1", version: int | None = None
) -> Revocation:
    r = Revocation(
        answer_id=answer_id,
        version=version,
        reason="synthetic revocation for test",
        reviewer_id=reviewer_id,
        at=DATE,
    )
    return r.model_copy(update={"signature": key.sign(r.signing_payload())})


def dissent(
    key: ReviewerKey, reviewer_id: str, answer_id: str = "ans-1", version: int = 1, did: str = "d1"
) -> ReviewerDissent:
    d = ReviewerDissent(
        dissent_id=did,
        answer_id=answer_id,
        version=version,
        reviewer_id=reviewer_id,
        note="synthetic disagreement",
        at=DATE,
    )
    return d.model_copy(update={"signature": key.sign(d.signing_payload())})
