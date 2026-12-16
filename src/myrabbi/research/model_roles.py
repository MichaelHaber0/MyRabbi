"""The MODEL ROLE SPLIT (Phase 3, section 6): six OPTIONAL roles, deterministic software by default.

Rules that hold for every role (each has a test):

* Every role is OPTIONAL. The research agent works with none of them; deterministic software
  does each job by default.
* Only LOCAL models may be used (``is_local``): source text can be under licences that forbid
  external processing. A non-local model is refused at construction (and again before each call).
* Role inputs that contain source text are ONLY ``untrusted_block`` strings (delimited data).
* Role OUTPUTS are wrapped in :class:`Untrusted` and are internal. They are treated as hints that
  deterministic code re-checks (substring / existence / sanitising); nothing a model returns is
  ever released, rendered to a user, or counted as verification.
* No role can approve, verify, release or edit rules: the Protocols have no such methods and an
  object that exposes one is refused (``assert_role_has_no_authority``). A model never verifies
  itself.
* ``ModelAgreementIsNotCorrectness``: two models agreeing is recorded as an observation and
  changes NOTHING in release logic.

``FakeModel`` and friends are deterministic test doubles (scripted outputs, call recording).
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal, Protocol, runtime_checkable

from myrabbi.citations import Citation
from myrabbi.errors import FailClosedError


class ModelRoleError(FailClosedError):
    """A model role was misused (non-local model, or a model object that claims authority)."""


class NonLocalModelError(ModelRoleError):
    """Only local models may see source text (no hosted inference)."""


class ConcernSeverity(StrEnum):
    INFO = "info"  # recorded as a gap; changes nothing else
    CAUTION = "caution"  # forces human review
    BLOCKING = "blocking"  # the release becomes MORE cautious (never less)


@dataclass(frozen=True, slots=True)
class Untrusted[T]:
    """Output of a model. There is deliberately NO ``verified`` / ``approved`` attribute."""

    value: T
    model_id: str


# ---- role payloads (all plain data) -----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UnderstandingHints:
    sub_questions: tuple[str, ...] = ()
    extra_terms: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ExtractedSpan:
    ref: str
    text: str  # must be an exact substring of the passage at ``ref`` or it is discarded
    label: str = "other"  # 'exception' | 'condition' | 'qualification' | 'other'


@dataclass(frozen=True, slots=True)
class ComparisonNote:
    ref_a: str
    ref_b: str
    note: str = ""  # never stored: only the pair is kept, flagged UNVERIFIED


@dataclass(frozen=True, slots=True)
class DraftOutput:
    """A model's INTERNAL draft. Quotes and refs in it are verified by code or the draft is
    dropped. The text itself is never released and is kept only as a hash."""

    text: str
    citations: tuple[Citation, ...] = ()


@dataclass(frozen=True, slots=True)
class CriticConcern:
    severity: ConcernSeverity
    note: str = ""


# ---- the six roles ----------------------------------------------------------------------------


@runtime_checkable
class QuestionUnderstander(Protocol):
    is_local: bool
    model_id: str

    def understand(
        self, question: str, context: Sequence[str]
    ) -> Untrusted[UnderstandingHints]: ...


@runtime_checkable
class QueryGenerator(Protocol):
    is_local: bool
    model_id: str

    def generate(
        self, terms: Sequence[str], known_refs: Sequence[str], limit: int
    ) -> Untrusted[tuple[str, ...]]: ...


@runtime_checkable
class EvidenceExtractor(Protocol):
    is_local: bool
    model_id: str

    def extract(self, blocks: Sequence[str]) -> Untrusted[tuple[ExtractedSpan, ...]]: ...


@runtime_checkable
class SourceComparer(Protocol):
    is_local: bool
    model_id: str

    def compare(self, blocks: Sequence[str]) -> Untrusted[tuple[ComparisonNote, ...]]: ...


@runtime_checkable
class DraftExplainer(Protocol):
    is_local: bool
    model_id: str

    def draft(self, blocks: Sequence[str]) -> Untrusted[DraftOutput]: ...


@runtime_checkable
class AdversarialCritic(Protocol):
    is_local: bool
    model_id: str

    def critique(
        self, blocks: Sequence[str], findings: Sequence[str]
    ) -> Untrusted[tuple[CriticConcern, ...]]: ...


# Methods no role may expose: a model that can "verify" or "approve" is not a model we run.
FORBIDDEN_ROLE_ATTRIBUTES: frozenset[str] = frozenset(
    {
        "verify",
        "approve",
        "release",
        "authorize",
        "authorise",
        "seal",
        "sign",
        "edit_rules",
        "amend",
        "set_category",
        "rule",
        "pasken",
    }
)


def assert_role_has_no_authority(model: object) -> None:
    bad = sorted(a for a in FORBIDDEN_ROLE_ATTRIBUTES if hasattr(model, a))
    if bad:
        raise ModelRoleError(f"a model role may not expose authority methods: {bad}")


def require_local(model: object, role: str) -> None:
    """Refuse non-local models and models that expose authority. Fail closed on anything odd."""
    if getattr(model, "is_local", None) is not True:
        raise NonLocalModelError(
            f"{role}: only local models may see source text (no hosted inference)"
        )
    assert_role_has_no_authority(model)


# ---- agreement guard --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AgreementObservation:
    """Two or more models agreed (or not). Recorded for humans; never an input to release."""

    n_models: int
    agree: bool
    effect_on_release: Literal["none"] = "none"


class ModelAgreementIsNotCorrectness:
    """Guard: model agreement is not evidence. It cannot verify a quote, resolve a dispute,
    raise a release category, or lower any check. The agent only ever calls :meth:`observe` and
    stores the result; there is no code path that reads ``agree`` to decide a release."""

    @staticmethod
    def fingerprint(text: str) -> str:
        """Agreement is judged on whitespace/case-normalised content, nothing fuzzier."""
        norm = " ".join(text.split()).casefold()
        return hashlib.sha256(norm.encode()).hexdigest()

    @classmethod
    def observe(cls, outputs: Sequence[str]) -> AgreementObservation:
        fps = [cls.fingerprint(o) for o in outputs]
        return AgreementObservation(n_models=len(fps), agree=len(fps) >= 2 and len(set(fps)) == 1)


# ---- test doubles -----------------------------------------------------------------------------


@dataclass
class FakeModel:
    """Base of the fake family: local by default, records every input it is shown."""

    model_id: str = "fake-model"
    is_local: bool = True
    raises: Exception | None = None
    calls: int = field(default=0, init=False)
    seen: list[object] = field(default_factory=list, init=False)

    def _enter(self, payload: object) -> None:
        self.calls += 1
        self.seen.append(payload)
        if self.raises is not None:
            raise self.raises


@dataclass
class FakeUnderstander(FakeModel):
    model_id: str = "fake-understander"
    hints: UnderstandingHints = field(default_factory=UnderstandingHints)

    def understand(self, question: str, context: Sequence[str]) -> Untrusted[UnderstandingHints]:
        self._enter((question, tuple(context)))
        return Untrusted(self.hints, self.model_id)


@dataclass
class FakeQueryGenerator(FakeModel):
    model_id: str = "fake-query-generator"
    queries: tuple[str, ...] = ()

    def generate(
        self, terms: Sequence[str], known_refs: Sequence[str], limit: int
    ) -> Untrusted[tuple[str, ...]]:
        self._enter((tuple(terms), tuple(known_refs), limit))
        return Untrusted(self.queries, self.model_id)


@dataclass
class FakeEvidenceExtractor(FakeModel):
    model_id: str = "fake-extractor"
    spans: tuple[ExtractedSpan, ...] = ()

    def extract(self, blocks: Sequence[str]) -> Untrusted[tuple[ExtractedSpan, ...]]:
        self._enter(tuple(blocks))
        return Untrusted(self.spans, self.model_id)


@dataclass
class FakeSourceComparer(FakeModel):
    model_id: str = "fake-comparer"
    notes: tuple[ComparisonNote, ...] = ()

    def compare(self, blocks: Sequence[str]) -> Untrusted[tuple[ComparisonNote, ...]]:
        self._enter(tuple(blocks))
        return Untrusted(self.notes, self.model_id)


@dataclass
class FakeDraftExplainer(FakeModel):
    model_id: str = "fake-explainer"
    output: DraftOutput = field(default_factory=lambda: DraftOutput(text=""))
    make: Callable[[Sequence[str]], DraftOutput] | None = None

    def draft(self, blocks: Sequence[str]) -> Untrusted[DraftOutput]:
        self._enter(tuple(blocks))
        out = self.make(blocks) if self.make is not None else self.output
        return Untrusted(out, self.model_id)


@dataclass
class FakeCritic(FakeModel):
    model_id: str = "fake-critic"
    concerns: tuple[CriticConcern, ...] = ()

    def critique(
        self, blocks: Sequence[str], findings: Sequence[str]
    ) -> Untrusted[tuple[CriticConcern, ...]]:
        self._enter((tuple(blocks), tuple(findings)))
        return Untrusted(self.concerns, self.model_id)


@dataclass
class AuthorityClaimingModel(FakeCritic):
    """A (bad) model object that exposes an ``approve`` method. The agent must refuse it."""

    def approve(self) -> bool:  # pragma: no cover - never legitimately called
        return True
