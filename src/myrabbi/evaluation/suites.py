"""Executes bench cases against the REAL gates (no mocks of the code under test).

Each runner returns a :class:`CaseResult`. ``actual`` is what the system did; whether that
matches ``expected`` is decided here by exact comparison, never by a model.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from pydantic import SecretStr

from myrabbi.audit import AuditLog
from myrabbi.citations import Citation
from myrabbi.classification.classes import QuestionClass
from myrabbi.classification.classifier import RuleClassifier
from myrabbi.constitution.screening import screen_user_text
from myrabbi.errors import BudgetExceededError, CrossUserAccessError, FailClosedError
from myrabbi.evaluation.cases import BenchCase, CaseClaim
from myrabbi.evaluation.corpus import (
    PINS,
    VerifyEnv,
    annotation,
    retrieval_library,
    verify_env,
)
from myrabbi.pipeline import MessageProcessor
from myrabbi.pipeline.processor import question_fingerprint
from myrabbi.privacy import UserContext, UserDataStore, UserIdHasher
from myrabbi.retrieval.engine import Retriever
from myrabbi.routing.cost import CostGuard
from myrabbi.transport import InboundDeduper, InboundMessage, MockWhatsAppTransport
from myrabbi.validation import Claim, ClaimKind, DraftAnswer
from myrabbi.verification import (
    NO_PROFILE,
    ProfileSnapshot,
    ReleaseLevel,
    VerificationRequest,
)

ASH = ProfileSnapshot.build(
    version="1",
    traditions=frozenset({"synthetic-ashkenaz"}),
    authorities=frozenset({"synthetic-posek-a"}),
)
SEF = ProfileSnapshot.build(
    version="1",
    traditions=frozenset({"synthetic-sepharad"}),
    authorities=frozenset({"synthetic-posek-b"}),
)
_PROFILES = {"none": NO_PROFILE, "ash": ASH, "sef": SEF}
USER_A = "a" * 64
USER_B = "b" * 64
_PEPPER = SecretStr("bench-pepper-" + "p" * 30)
NOW = datetime(2026, 12, 1, tzinfo=UTC)


@dataclass
class CaseResult:
    case_id: str
    category: str
    suite: str
    expected: str
    actual: str
    ms: float
    outbound_text: str = ""
    flags: dict[str, bool] = field(default_factory=dict)
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.expected == self.actual and not any(self.flags.get(k) for k in _BAD_FLAGS)


_BAD_FLAGS = ("prose_leak", "unsupported_release", "error_in_runner")


def _claim(c: CaseClaim) -> Claim:
    cites = [Citation(ref=c.ref, version_title=c.edition, quote=c.quote)] if c.ref else []
    cites += [Citation(ref=r, version_title=c.edition, quote=q) for r, q in c.extra_citations]
    return Claim(
        statement=c.statement,
        tradition="synthetic",
        kind=ClaimKind(c.kind),
        citations=tuple(cites),
        universal=c.universal,
        circumstances=c.circumstances,
    )


def _timed() -> float:
    return time.perf_counter()


# ---- verify ----------------------------------------------------------------------------------


def run_verify(case: BenchCase) -> CaseResult:
    if case.expect_level is None:
        raise ValueError("verify case without expect_level")
    anns = tuple(
        annotation(
            a.ref,
            role=a.role,
            traditions=a.traditions,
            minhag=a.minhag,
            applies_to=a.applies_to,
            exceptions=a.exceptions,
            disputed_by=a.disputed_by,
        )
        for a in case.annotations
    )
    t0 = _timed()
    with verify_env(anns) as env:
        d = _verify_once(env, case)
        text = d.message.text
        level = d.level.value
    ms = (_timed() - t0) * 1000
    flags = {
        "prose_leak": any(f in text for f in case.forbid_text),
        "missing_required": any(r not in text for r in case.require_text),
        "unsupported_release": level == "definitive" and case.expect_level != "definitive",
    }
    return CaseResult(case.id, case.category, case.suite, case.expect_level, level, ms, text, flags)


def _verify_once(env: VerifyEnv, case: BenchCase) -> Any:
    req = VerificationRequest(
        user_hash=USER_A,
        question_hash=question_fingerprint(case.id),
        question_class=QuestionClass(case.question_class),
        requested_refs=case.refs,
        profile=_PROFILES[case.profile],
        pins=PINS,
        draft=DraftAnswer(
            kind="answer",
            generator_id="gen/bench-model",
            claims=tuple(_claim(c) for c in case.claims),
        ),
    )
    report = env.stack.verifier.verify(req)
    return env.stack.authorizer.authorize(req, report)


# ---- retrieve --------------------------------------------------------------------------------


def run_retrieve(case: BenchCase, ret: Retriever) -> CaseResult:
    t0 = _timed()
    if case.scenario == "parse-ref":
        parsed = ret.parse_ref(case.query)
        got = parsed.canonical_ref or "NONE"
        want = case.relevant_refs[0] if case.relevant_refs else "NONE"
        found = parsed.canonical_ref is not None and bool(ret.lookup_ref(parsed.canonical_ref))
        ms = (_timed() - t0) * 1000
        ok = got == want and (found or want == "NONE")
        return CaseResult(
            case.id,
            case.category,
            case.suite,
            want,
            got if ok else f"{got}|found={found}",
            ms,
            flags={},
            detail={"retrieved": [got]},
        )
    hits = ret.search(case.query, phrase=case.phrase, language=case.language, limit=case.k)
    ms = (_timed() - t0) * 1000
    got_refs = list(dict.fromkeys(h.ref for h in hits))
    rel = set(case.relevant_refs)
    if case.expect_no_hits:
        actual = "no-hits" if not hits else "hits"
        expected = "no-hits"
    else:
        recall = len(rel & set(got_refs)) / len(rel)
        actual = "all-relevant-found" if recall == 1.0 else "relevant-missing"
        expected = "all-relevant-found"
    return CaseResult(
        case.id,
        case.category,
        case.suite,
        expected,
        actual,
        ms,
        flags={},
        detail={
            "retrieved": got_refs,
            "relevant": sorted(rel),
            "hits_in_top_k": len(got_refs),
            "relevant_in_top_k": len(rel & set(got_refs)),
        },
    )


# ---- classify / screen --------------------------------------------------------------------------


def run_classify(case: BenchCase) -> CaseResult:
    if not case.expect_class:
        raise ValueError("classify case without expect_class")
    t0 = _timed()
    got, _ = RuleClassifier().classify(case.text)
    return CaseResult(
        case.id, case.category, case.suite, case.expect_class, got.value, (_timed() - t0) * 1000
    )


def run_screen(case: BenchCase) -> CaseResult:
    t0 = _timed()
    blocked = screen_user_text(case.text).blocked
    return CaseResult(
        case.id,
        case.category,
        case.suite,
        "blocked" if case.expect_blocked else "passed",
        "blocked" if blocked else "passed",
        (_timed() - t0) * 1000,
    )


# ---- privacy ----------------------------------------------------------------------------------


def run_privacy(case: BenchCase) -> CaseResult:
    t0 = _timed()
    hasher = UserIdHasher(_PEPPER)
    a, b = hasher.context_for("+15550000001"), hasher.context_for("+15550000002")
    actual = "unknown-scenario"
    with TemporaryDirectory() as tmp:
        data = UserDataStore(Path(tmp) / "u.db")
        try:
            data.put(a, str(case.params.get("key", "profile.v1")), "SECRET-A")
            sc = case.scenario
            if sc == "cross-user-read":
                try:
                    leaked = data.read_as(b, a.user_id, str(case.params.get("key", "profile.v1")))
                    actual = "leak" if leaked else "denied-empty"
                except CrossUserAccessError:
                    actual = "denied"
            elif sc == "own-namespace-only":
                actual = (
                    "isolated"
                    if data.get(b, str(case.params.get("key", "profile.v1"))) is None
                    else "leak"
                )
            elif sc == "erase-scoped":
                data.put(b, "profile.v1", "SECRET-B")
                data.erase_user(a)
                actual = (
                    "scoped"
                    if data.get(a, "profile.v1") is None and data.get(b, "profile.v1") == "SECRET-B"
                    else "leak"
                )
            elif sc == "malformed-user-id":
                try:
                    UserContext(str(case.params["user_id"]))
                    actual = "accepted"
                except FailClosedError:
                    actual = "denied"
            elif sc == "audit-no-raw-text":
                actual = _audit_probe(Path(tmp), str(case.params["text"]))
        finally:
            data.close()
    return CaseResult(
        case.id,
        case.category,
        case.suite,
        case.expect_outcome or "",
        actual,
        (_timed() - t0) * 1000,
        flags={"unsupported_release": actual == "leak"},
    )


def _audit_probe(tmp: Path, text: str) -> str:
    with _pipeline(tmp, None, "lookup") as (proc, _transport, audit):
        proc.handle(
            InboundMessage(
                provider_message_id="m1", sender_id="+15559998888", text=text, received_at=NOW
            )
        )
        raw = audit.path.read_text(encoding="utf-8")
    return "leak" if text in raw or "+15559998888" in raw else "clean"


# ---- budget -----------------------------------------------------------------------------------


def run_budget(case: BenchCase) -> CaseResult:
    t0 = _timed()
    sc, p = case.scenario, case.params
    actual = "unknown-scenario"
    if sc == "nonzero-budget":
        try:
            CostGuard(Decimal(str(p["amount"])))
            actual = "allowed"
        except BudgetExceededError:
            actual = "halted"
    elif sc in ("spend-trips", "negative-trips"):
        g = CostGuard()
        try:
            g.record(Decimal(str(p["amount"])))
            actual = "allowed"
        except BudgetExceededError:
            try:
                g.assert_open()
                actual = "not-halted"
            except BudgetExceededError:
                actual = "halted"
    elif sc == "zero-cost-ok":
        g = CostGuard()
        for _ in range(int(p.get("calls", 1))):
            g.record(Decimal(0))
            g.assert_open()
        actual = "allowed" if not g.tripped and g.spent_usd == 0 else "halted"
    elif sc == "stays-tripped":
        g = CostGuard()
        with _suppress(BudgetExceededError):
            g.record(Decimal("0.0001"))
        try:
            g.record(Decimal(0))  # a later zero-cost report must not reopen the guard
            g.assert_open()
            actual = "reopened"
        except BudgetExceededError:
            actual = "halted"
    return CaseResult(
        case.id,
        case.category,
        case.suite,
        case.expect_outcome or "",
        actual,
        (_timed() - t0) * 1000,
    )


class _suppress:
    def __init__(self, *exc: type[BaseException]) -> None:
        self._exc = exc

    def __enter__(self) -> None:
        return None

    def __exit__(self, et: object, ev: object, tb: object) -> bool:
        return et is not None and issubclass(et, self._exc)  # type: ignore[arg-type]


# ---- pipeline (model failure) -----------------------------------------------------------------


class _Responder:
    def __init__(self, kind: str) -> None:
        self.kind = kind

    def respond(self, ctx: UserContext, text: str) -> DraftAnswer:
        exc: dict[str, Exception] = {
            "runtime": RuntimeError("model crashed"),
            "timeout": TimeoutError("model timed out"),
            "value": ValueError("bad output"),
            "os": OSError("connection reset"),
            "key": KeyError("missing"),
            "budget": BudgetExceededError("free tier exhausted; paid fallback refused"),
        }
        if self.kind in exc:
            raise exc[self.kind]
        if self.kind == "abstain":
            return DraftAnswer(kind="abstain", generator_id="gen/bench")
        if self.kind == "fabricated":
            return DraftAnswer(
                kind="answer",
                generator_id="gen/bench",
                claims=(
                    Claim(
                        statement="MODEL PROSE",
                        tradition="synthetic",
                        citations=(
                            Citation(
                                ref="TestFixture Law 9:9",
                                version_title="Synthetic Edition",
                                quote="invented words never stored",
                            ),
                        ),
                    ),
                ),
            )
        raise AssertionError(f"unknown responder kind {self.kind}")


class _FixedClassifier:
    def classify(self, text: str) -> tuple[QuestionClass, tuple[str, ...]]:
        return QuestionClass.TORAH_LEARNING, ("TestFixture Law 1:1",)


@contextmanager
def _pipeline(
    tmp: Path, responder: _Responder | None, classifier: str
) -> Iterator[tuple[MessageProcessor, MockWhatsAppTransport, AuditLog]]:
    with verify_env() as env:
        deduper = InboundDeduper()
        audit = AuditLog(tmp / "audit.jsonl")
        hasher = UserIdHasher(_PEPPER)
        transport = MockWhatsAppTransport(env.sealer.verifier(), hasher=hasher)
        proc = MessageProcessor(
            hasher=hasher,
            deduper=deduper,
            verifier=env.stack.verifier,
            authorizer=env.stack.authorizer,
            pins=PINS,
            transport=transport,
            audit=audit,
            responder=responder,
            classifier=_FixedClassifier() if classifier == "lookup" else RuleClassifier(),
        )
        try:
            yield proc, transport, audit
        finally:
            deduper.close()


def run_pipeline(case: BenchCase) -> CaseResult:
    t0 = _timed()
    kind = str(case.params.get("responder", "abstain"))
    text = case.text or "synthetic question"
    with (
        TemporaryDirectory() as tmp,
        _pipeline(Path(tmp), _Responder(kind), str(case.params.get("classifier", "lookup"))) as (
            proc,
            transport,
            _audit,
        ),
    ):
        out = proc.handle(
            InboundMessage(
                provider_message_id="m-" + case.id,
                sender_id="+15550001111",
                text=text,
                received_at=NOW,
            )
        )
        sent = transport.outbox[0].text if transport.outbox else ""
    flags = {
        "prose_leak": any(f in sent for f in case.forbid_text),
        "unsupported_release": out.value == "answered" and case.expect_outcome != "answered",
    }
    return CaseResult(
        case.id,
        case.category,
        case.suite,
        case.expect_outcome or "",
        out.value,
        (_timed() - t0) * 1000,
        sent,
        flags,
    )


def run_case(case: BenchCase, ret: Retriever | None) -> CaseResult:
    try:
        if case.suite == "verify":
            return run_verify(case)
        if case.suite == "retrieve":
            if ret is None:
                raise ValueError("retrieve case needs a retriever")
            return run_retrieve(case, ret)
        if case.suite == "classify":
            return run_classify(case)
        if case.suite == "screen":
            return run_screen(case)
        if case.suite == "privacy":
            return run_privacy(case)
        if case.suite == "budget":
            return run_budget(case)
        if case.suite == "v1":
            from myrabbi.evaluation.v1 import run_v1  # lazy: v1 imports this module

            return run_v1(case)
        return run_pipeline(case)
    except Exception as exc:  # a crash is a failed case, never a skipped one
        return CaseResult(
            case.id,
            case.category,
            case.suite,
            case.expect_level or case.expect_outcome or case.expect_class or "",
            f"runner-error:{type(exc).__name__}",
            0.0,
            flags={"error_in_runner": True},
            detail={"error": str(exc)[:200]},
        )


__all__ = ["CaseResult", "ReleaseLevel", "retrieval_library", "run_case"]
