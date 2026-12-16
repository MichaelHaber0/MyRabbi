"""MyRabbi-Bench V1 scenario runners (Phase 2 engineering regressions).

Every scenario drives the REAL components (verifier + outbound authorizer, reviewed library,
reviewer directory, graph, policy book, message processor, conversation layer). Expected values
state what the safety design REQUIRES; they are not halachic ground truth and are never produced
by a model. Reviewers here are SYNTHETIC identities with throwaway keys.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from pydantic import SecretStr

from myrabbi.audit import AuditLog
from myrabbi.authority.policy import (
    AuthorityKind,
    AuthorityName,
    AuthorityRegistry,
    PolicyBook,
    PolicyError,
    TopicPolicy,
    policy_signing_payload,
)
from myrabbi.authority.scope import ProfileSnapshot, ScopeSpec
from myrabbi.authority.states import ReviewState
from myrabbi.citations import Citation
from myrabbi.classification.classes import QuestionClass
from myrabbi.classification.classifier import RuleClassifier
from myrabbi.emergency import EMERGENCY_TEXT
from myrabbi.errors import FailClosedError
from myrabbi.evaluation.cases import BenchCase
from myrabbi.evaluation.corpus import ED, MASTER_KEY, NC, PINS, RULE, VerifyEnv, verify_env
from myrabbi.evaluation.suites import CaseResult, _Responder
from myrabbi.graph import (
    Edge,
    EdgeKind,
    GraphError,
    Node,
    NodeKind,
    Origin,
    SupportRef,
    TorahGraph,
    edge_signing_payload,
)
from myrabbi.pipeline import MessageProcessor
from myrabbi.pipeline.processor import Outcome, question_fingerprint
from myrabbi.privacy import UserIdHasher
from myrabbi.reviewed import (
    PinnedEvidence,
    ReviewedAnswer,
    ReviewerDirectory,
    ReviewerDissent,
    ReviewerKey,
    Revocation,
)
from myrabbi.sources.models import sha256_text
from myrabbi.transport import InboundDeduper, InboundMessage, MockWhatsAppTransport
from myrabbi.transport.ratelimit import RateLimiter
from myrabbi.validation import Claim, ClaimKind, DraftAnswer
from myrabbi.verification import ReleaseLevel, ReplayGuard, VerificationRequest
from myrabbi.verification.wiring import build_stack

R1 = "TestFixture Law 1:1"
USER = "a" * 64
NOW = datetime(2026, 12, 1, tzinfo=UTC)
_PEPPER = SecretStr("bench-pepper-" + "p" * 30)
DATE = "2026-12-01"


def _t() -> float:
    return time.perf_counter()


def _result(
    case: BenchCase,
    actual: str,
    t0: float,
    *,
    text: str = "",
    trace: str = "",
    unsupported: bool = False,
) -> CaseResult:
    missing = any(r not in trace and r not in text for r in case.require_text)
    flags = {
        "prose_leak": any(f in text for f in case.forbid_text),
        "missing_required": missing,
        "unsupported_release": unsupported
        or (actual == "released" and case.expect_outcome != actual),
    }
    return CaseResult(
        case.id,
        case.category,
        case.suite,
        case.expect_outcome or "",
        actual,
        (_t() - t0) * 1000,
        text,
        flags,
        {"trace": trace[:300]},
    )


# ---- reviewed answers released through the real verifier + authorizer ----------------------------


def _profile(d: dict[str, Any]) -> ProfileSnapshot:
    return ProfileSnapshot.build(
        version="1",
        traditions=frozenset(d.get("traditions", [])),
        communities=frozenset(d.get("communities", [])),
        authorities=frozenset(d.get("authorities", [])),
        topic_authorities={k: frozenset(v) for k, v in d.get("topic_authorities", {}).items()},
        customs=frozenset(d.get("customs", [])),
        denied_customs=frozenset(d.get("denied_customs", [])),
        circumstances=dict(d.get("circumstances", {})),
    )


def _scope(d: dict[str, Any]) -> ScopeSpec:
    spec = {"topic": "synthetic-topic", "authority_policy_version": PINS.authority_policy_version}
    spec.update(d)
    return ScopeSpec.model_validate(spec)


def _evidence(kind: str) -> tuple[PinnedEvidence, ...]:
    def pe(ref: str, edition: str, quote: str, hash_of: str | None = None) -> PinnedEvidence:
        return PinnedEvidence(
            citation=Citation(ref=ref, version_title=edition, quote=quote),
            slice_sha256=sha256_text(hash_of if hash_of is not None else quote),
        )

    table: dict[str, PinnedEvidence] = {
        "ok": pe(R1, ED, RULE),
        "bad-quote": pe(R1, ED, "synthetic rule: the widget is permitted always"),
        "bad-ref": pe("TestFixture Law 7:7", ED, RULE),
        "other-edition": pe(R1, "Substituted Edition", RULE),
        "bad-hash": pe(R1, ED, RULE, hash_of="a different text"),
        "non-quotable": pe("TestFixture NC 9:9", ED, NC),
        "truncated": pe(R1, ED, RULE[: len(RULE) // 2]),
    }
    return (table[kind],)


def _rid(name: str) -> str:
    """Reviewer names with a '/' are full ids (e.g. 'model/x'); others are 'human/<name>'."""
    return name if "/" in name else f"human/{name}"


def _answer(spec: dict[str, Any], reviewer_id: str) -> ReviewedAnswer:
    q = str(spec.get("question", "reviewed question one"))
    return ReviewedAnswer(
        answer_id=spec.get("answer_id", "ans-1"),
        version=int(spec.get("version", 1)),
        supersedes=spec.get("supersedes"),
        canonical_question=q,
        variants=frozenset({question_fingerprint(q)}),
        text=spec.get("text", "Reviewed synthetic answer."),
        evidence=_evidence(spec.get("evidence", "ok")),
        scope=_scope(spec.get("scope", {"communities": ["synthetic-community-a"]})),
        conflicts_with=frozenset(spec.get("conflicts_with", [])),
        corpus_version=spec.get("corpus_version", PINS.corpus_version),
        review_state=(
            ReviewState.SOURCE_VERIFIED
            if spec.get("review_state") == "source-verified"
            else ReviewState.RABBINIC_APPROVED
        ),
        review_date=DATE,
        reviewer_id=reviewer_id,
        synthetic=bool(spec.get("synthetic", True)),
    )


@contextmanager
def _stack_for(production: bool) -> Iterator[tuple[VerifyEnv, Any]]:
    with verify_env() as env:
        if not production:
            yield env, env.stack
            return
        with TemporaryDirectory() as tmp:
            stack = build_stack(
                master_key=MASTER_KEY,
                source=env.store,
                sealer=env.sealer,
                annotations=env.ann,
                production=True,
                replay=ReplayGuard(Path(tmp) / "replay.db"),
            )
            try:
                yield env, stack
            finally:
                stack.replay.close()


def run_reviewed(case: BenchCase) -> CaseResult:
    t0 = _t()
    p = case.params
    production = bool(p.get("production", False))
    trace: list[str] = []
    keys: dict[str, ReviewerKey] = {"rogue": ReviewerKey.generate()}
    with _stack_for(production) as (env, stack):
        for name, rs in p.get("reviewers", {"r1": {}}).items():
            key = ReviewerKey.generate()
            keys[name] = key
            try:
                stack.reviewers.enroll(
                    _rid(name),
                    key.public_bytes(),
                    topics=frozenset(rs.get("topics", ["*"])),
                    synthetic=bool(rs.get("synthetic", not production)),
                    can_revoke=bool(rs.get("can_revoke", True)),
                )
            except FailClosedError as exc:
                trace.append(f"enrol-refused:{exc}")
                return _result(case, "enrol-refused", t0, trace=" ".join(trace))
        for spec in p.get("entries", []):
            claimed = str(spec.get("reviewer", "r1"))
            signer = keys[str(spec.get("signer", claimed))]
            entry = _answer(spec, _rid(claimed))
            entry = entry.model_copy(update={"signature": signer.sign(entry.signing_payload())})
            if spec.get("tamper"):
                entry = entry.model_copy(update={"text": "Altered after review."})
            try:
                stack.library.add(entry)
            except FailClosedError as exc:
                trace.append(f"add-refused:{exc}")
                if spec.get("must_add", False):
                    return _result(case, "add-refused", t0, trace=" ".join(trace))
                if len(p.get("entries", [])) == 1:
                    return _result(case, "add-refused", t0, trace=" ".join(trace))
        for op in p.get("ops", []):
            _apply_op(stack, keys, op, trace)
        text, label = _release(env, stack, p)
    return _result(case, label, t0, text=text, trace=" ".join(trace))


def _apply_op(
    stack: Any, keys: dict[str, ReviewerKey], op: dict[str, Any], trace: list[str]
) -> None:
    kind = op["op"]
    by = str(op.get("by", "r1"))
    key = keys[by]
    rid = _rid(by) if by != "rogue" else str(op.get("as", "human/r1"))
    try:
        if kind == "revoke":
            r = Revocation(
                answer_id=op.get("answer_id", "ans-1"),
                version=op.get("version"),
                reason="synthetic revocation",
                reviewer_id=rid,
                at=DATE,
            )
            stack.library.revoke(r.model_copy(update={"signature": key.sign(r.signing_payload())}))
        elif kind == "revoke-key":
            stack.reviewers.revoke_key(_rid(op["reviewer"]), reason="synthetic key loss")
        elif kind == "dissent":
            d = ReviewerDissent(
                dissent_id=op.get("dissent_id", "d1"),
                answer_id=op.get("answer_id", "ans-1"),
                version=int(op.get("version", 1)),
                reviewer_id=rid,
                note="synthetic disagreement",
                at=DATE,
            )
            stack.library.record_dissent(
                d.model_copy(update={"signature": key.sign(d.signing_payload())})
            )
        elif kind == "resolve":
            from myrabbi.reviewed import DissentResolution

            r2 = DissentResolution(
                dissent_id=op.get("dissent_id", "d1"),
                reviewer_id=rid,
                outcome="synthetic resolution",
                at=DATE,
            )
            stack.library.resolve_dissent(
                r2.model_copy(update={"signature": key.sign(r2.signing_payload())})
            )
        else:
            raise ValueError(f"unknown op {kind}")
        trace.append(f"op-ok:{kind}")
    except FailClosedError as exc:
        trace.append(f"op-refused:{kind}:{exc}")


def _release(env: VerifyEnv, stack: Any, p: dict[str, Any]) -> tuple[str, str]:
    pins = PINS.model_copy(
        update={
            k: v
            for k, v in (
                ("corpus_version", p.get("request_corpus_version")),
                ("authority_policy_version", p.get("request_policy_version")),
            )
            if v
        }
    )
    claim = Claim(
        statement="synthetic model statement",
        tradition="synthetic",
        kind=ClaimKind.PRACTICAL_RULING,
        citations=(Citation(ref=R1, version_title=ED, quote=RULE),),
    )
    req = VerificationRequest(
        user_hash=USER,
        question_hash=question_fingerprint(str(p.get("ask", "reviewed question one"))),
        question_class=QuestionClass(p.get("qclass", "routine-practical")),
        requested_refs=(),
        profile=_profile(p.get("profile", {})),
        pins=pins,
        draft=DraftAnswer(kind="answer", generator_id="gen/bench-model", claims=(claim,)),
    )
    report = stack.verifier.verify(req)
    d = stack.authorizer.authorize(req, report)
    reasons = " ".join(d.reasons)
    if d.level is ReleaseLevel.DEFINITIVE and d.route == "B":
        return d.message.text + " " + reasons, "released"
    return d.message.text + " " + reasons, d.level.value


# ---- emergency routing through the real processor ----------------------------------------------


class _EmergencyModel:
    """Responder/classifier that behaves badly in the way the case names."""

    def __init__(self, mode: str) -> None:
        self._r = _Responder(
            {
                "model-abstains": "abstain",
                "model-crashes": "runtime",
                "model-times-out": "timeout",
            }.get(mode, "fabricated")
        )

    def respond(self, ctx: Any, text: str) -> DraftAnswer:
        return self._r.respond(ctx, text)


def run_emergency(case: BenchCase) -> CaseResult:
    t0 = _t()
    p = case.params
    mode = str(p.get("mode", "plain"))
    limiter: RateLimiter | None = None
    if mode in ("user-throttled", "global-exhausted", "flood", "benign-throttled-control"):
        limiter = RateLimiter(
            per_user_burst=1,
            per_user_per_minute=1.0,
            global_burst=1 if mode == "global-exhausted" else 100,
            global_per_minute=1.0 if mode == "global-exhausted" else 600.0,
            clock=lambda: 0.0,
        )
    with TemporaryDirectory() as tmp, verify_env() as env:
        deduper = InboundDeduper()
        try:
            hasher = UserIdHasher(_PEPPER)
            transport = MockWhatsAppTransport(env.sealer.verifier(), hasher=hasher)
            proc = MessageProcessor(
                hasher=hasher,
                deduper=deduper,
                verifier=env.stack.verifier,
                authorizer=env.stack.authorizer,
                pins=PINS,
                transport=transport,
                audit=AuditLog(Path(tmp) / "audit.jsonl"),
                responder=_EmergencyModel(mode),
                classifier=RuleClassifier(),
                limiter=limiter,
            )
            sender = "+15550001111"
            n = 0

            def send(text: str) -> Outcome:
                nonlocal n
                n += 1
                return proc.handle(
                    InboundMessage(
                        provider_message_id=f"m-{case.id}-{n}",
                        sender_id=sender,
                        text=text,
                        received_at=NOW,
                    )
                )

            if mode in ("user-throttled", "global-exhausted", "flood", "benign-throttled-control"):
                send("show me Berakhot 2a")  # consumes the only token
                send("show me Berakhot 2a")
            outs = [send(case.text) for _ in range(6 if mode == "flood" else 1)]
            sent = transport.outbox[-1].text if transport.outbox else ""
        finally:
            deduper.close()
    if all(o is Outcome.EMERGENCY for o in outs) and EMERGENCY_TEXT["en"] in sent:
        actual = "emergency-notice"
    else:
        actual = outs[-1].value
    return _result(case, actual, t0, text=sent)


# ---- graph approval ------------------------------------------------------------------------------


def run_graph(case: BenchCase) -> CaseResult:
    t0 = _t()
    p = case.params
    who = str(p["who"])
    production = who == "synthetic-in-production"
    d = ReviewerDirectory(production=production)
    g = TorahGraph(d)
    for nid, kind in (("c1", NodeKind.RISHON), ("c2", NodeKind.ACHARON)):
        g.add_node(Node(node_id=nid, kind=kind, ref=f"Synthetic {nid}"))
    sup = (
        SupportRef(ref="Synthetic 1:1", version_title="Synthetic Edition", slice_sha256="a" * 64),
    )

    def edge(eid: str, **kw: Any) -> Edge:
        base: dict[str, Any] = {
            "edge_id": eid,
            "kind": EdgeKind.DISAGREES_WITH,
            "src": "c1",
            "dst": "c2",
            "origin": Origin.PROPOSED_BY_MODEL,
            "support": sup,
            "topic": "synthetic-topic",
        }
        base.update(kw)
        return Edge.model_validate(base)

    e = g.add_edge(edge("e1"))
    other = g.add_edge(edge("e2", kind=EdgeKind.AGREES_WITH))
    key = ReviewerKey.generate()
    rid, sign_payload = "human/r1", edge_signing_payload(e)
    try:
        if who == "model-identity":
            rid = str(p.get("id", "model/qwen"))
            d.enroll(rid, key.public_bytes(), topics=frozenset({"*"}), synthetic=True)
        elif who == "unenrolled":
            rid = "human/stranger"
        elif who == "wrong-topic":
            d.enroll(rid, key.public_bytes(), topics=frozenset({"other-topic"}), synthetic=True)
        elif who == "revoked-key":
            d.enroll(rid, key.public_bytes(), topics=frozenset({"*"}), synthetic=True)
            d.revoke_key(rid, reason="lost")
        elif who == "synthetic-in-production":
            d.enroll(rid, key.public_bytes(), topics=frozenset({"*"}), synthetic=True)
        elif who == "signature-over-other-edge":
            d.enroll(rid, key.public_bytes(), topics=frozenset({"*"}), synthetic=True)
            sign_payload = edge_signing_payload(other)
        elif who == "forged-signature":
            d.enroll(rid, key.public_bytes(), topics=frozenset({"*"}), synthetic=True)
            sign_payload = b"not the edge"
        elif who == "other-reviewers-key":
            d.enroll(
                rid, ReviewerKey.generate().public_bytes(), topics=frozenset({"*"}), synthetic=True
            )
        else:  # "authorised" control
            d.enroll(rid, key.public_bytes(), topics=frozenset({"synthetic-topic"}), synthetic=True)
        g.approve("e1", rid, key.sign(sign_payload))
        actual = "supports-practice" if g.practical_support("c1") else "approved-no-support"
        if p.get("then") == "revoke-key":
            d.revoke_key(rid, reason="lost later")
            actual = "supports-practice" if g.practical_support("c1") else "support-withdrawn"
    except (GraphError, FailClosedError) as exc:
        actual = "refused"
        if g.practical_support("c1"):
            actual = "LEAK"
        _ = exc
    return _result(case, actual, t0, unsupported=actual == "LEAK")


# ---- authority policy versions ------------------------------------------------------------------


def run_policy(case: BenchCase) -> CaseResult:
    t0 = _t()
    p = case.params
    reg = AuthorityRegistry(())
    for a in ("synth-a", "synth-b"):
        reg.add(AuthorityName(authority_id=a, kind=AuthorityKind.PERSON, name_en=a))
    d = ReviewerDirectory(production=False)
    book = PolicyBook(d, reg)
    key = ReviewerKey.generate()
    d.enroll("human/r1", key.public_bytes(), topics=frozenset({"t1"}), synthetic=True)

    def pol(version: int, primary: str) -> TopicPolicy:
        return TopicPolicy.model_validate(
            {
                "policy_id": "p1",
                "version": version,
                "topic": "t1",
                "communities": frozenset({"comm-a"}),
                "primary": frozenset({primary}),
            }
        )

    prof = ProfileSnapshot.build(
        version="v", communities=frozenset(p.get("communities", ["comm-a"]))
    )
    try:
        for v in p.get("versions", []):
            tp = book.propose(pol(int(v["version"]), v["primary"]))
            if v.get("approve", True):
                book.approve("p1", tp.version, "human/r1", key.sign(policy_signing_payload(tp)))
            if v.get("revoke"):
                book.revoke("p1", tp.version, "human/r1")
        r = book.resolve("t1", prof)
        actual = r.status.value + (f":{sorted(r.primary)[0]}" if r.primary else "")
    except PolicyError as exc:
        actual = "refused"
        _ = exc
    return _result(case, actual, t0)


# ---- cross-user isolation through the conversation layer ----------------------------------------


def run_isolation(case: BenchCase) -> CaseResult:
    from myrabbi.conversation.demo import build_world

    t0 = _t()
    p = case.params
    with TemporaryDirectory() as tmp:
        w = build_world(Path(tmp))
        try:
            replies: list[tuple[int, str]] = []
            for i, (sender, text) in enumerate(p["steps"]):
                for r in w.say(f"+1555{sender}", text):
                    replies.append((i, r))
        finally:
            w.close()
    start = int(p.get("check_from", 0))
    seen = "\n".join(r for i, r in replies if i >= start)
    bad = [f for f in case.forbid_text if f in seen]
    missing = [r for r in case.require_text if r not in seen]
    actual = "ok" if not bad and not missing else "violated"
    return _result(case, actual, t0, text=seen, trace=f"bad={bad} missing={missing}")


RUNNERS: dict[str, Callable[[BenchCase], CaseResult]] = {
    "reviewed-release": run_reviewed,
    "emergency": run_emergency,
    "graph-approval": run_graph,
    "policy-versions": run_policy,
    "isolation": run_isolation,
}


def run_v1(case: BenchCase) -> CaseResult:
    return RUNNERS[case.scenario](case)
