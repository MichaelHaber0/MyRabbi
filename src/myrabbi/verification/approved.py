"""Answer class B: reviewed, reusable answers.

An entry is released only if (a) a HUMAN reviewer enrolled in trusted configuration
signed it, (b) it is bound to the current corpus version and its evidence still resolves
to the exact reviewed slices, (c) the asker's *declared* tradition is in the entry's
scope, and (d) the question matches the reviewed question fingerprint exactly (no fuzzy
matching: a near-miss question gets no reviewed answer).

The shipped library is EMPTY. Test fixtures are marked ``synthetic`` and are refused in
production mode. No AI generates entries and no entry is auto-approved.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.authority.states import ReviewState
from myrabbi.citations import Citation
from myrabbi.errors import FailClosedError
from myrabbi.verification.binding import VerifierKind, VerifierRegistry, canonical


class ApprovedAnswerError(FailClosedError):
    """An approved-answer entry failed signature/state checks."""


class PinnedEvidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    citation: Citation
    slice_sha256: str


class ApprovedAnswer(BaseModel):
    model_config = ConfigDict(frozen=True)

    answer_id: str = Field(min_length=1)
    question_fingerprint: str = Field(min_length=64, max_length=64)
    text: str = Field(min_length=1, max_length=3000)  # reviewed wording, sent verbatim
    evidence: tuple[PinnedEvidence, ...] = Field(min_length=1)
    traditions: frozenset[str] = Field(min_length=1)  # explicit scope; no "everyone" default
    circumstances: frozenset[str] = frozenset()
    corpus_version: str
    review_state: ReviewState
    reviewer_id: str
    synthetic: bool = False  # engineering fixture, not a real rabbinic approval
    signature: str

    def signing_payload(self) -> bytes:
        return canonical(self.model_dump(mode="json", exclude={"signature"}))


class ApprovedAnswerLibrary:
    def __init__(self, registry: VerifierRegistry, *, production: bool) -> None:
        self._registry = registry
        self._production = production
        self._by_fp: dict[str, ApprovedAnswer] = {}

    def add(self, entry: ApprovedAnswer) -> None:
        if entry.review_state is not ReviewState.RABBINIC_APPROVED:
            raise ApprovedAnswerError("entry is not RABBINIC_APPROVED")
        if entry.synthetic and self._production:
            raise ApprovedAnswerError("synthetic entries are refused in production mode")
        if not self._registry.verify_blob(
            entry.reviewer_id, VerifierKind.HUMAN, entry.signing_payload(), entry.signature
        ):
            raise ApprovedAnswerError("reviewer signature invalid or reviewer not enrolled")
        self._by_fp[entry.question_fingerprint] = entry

    def lookup(
        self, question_fingerprint: str, declared_tradition: str | None, corpus_version: str
    ) -> ApprovedAnswer | None:
        e = self._by_fp.get(question_fingerprint)
        if e is None or e.corpus_version != corpus_version:
            return None
        if declared_tradition is None or declared_tradition not in e.traditions:
            return None
        return e

    def get(self, answer_id: str) -> ApprovedAnswer | None:
        return next((e for e in self._by_fp.values() if e.answer_id == answer_id), None)

    def __len__(self) -> int:
        return len(self._by_fp)
