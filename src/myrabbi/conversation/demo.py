"""Offline demonstration world: the REAL pipeline over a SYNTHETIC corpus and mock WhatsApp.

Nothing here is religious content. The corpus is placeholder text ("synthetic widgets ..."), the
Hebrew edition is meaningless letter strings, the reviewer is a SYNTHETIC identity (refused in
production mode) and the reviewed answer is a made-up rule. It exists to exercise and demonstrate
behaviour (routing, scoping, abstention, privacy), never to suggest what Torah says.
"""

from __future__ import annotations

import itertools
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import SecretStr

from myrabbi.audit import AuditLog
from myrabbi.authority.policy import PolicyBook
from myrabbi.authority.scope import ScopeSpec
from myrabbi.authority.states import ReviewState
from myrabbi.citations import Citation
from myrabbi.classification.classifier import RuleClassifier
from myrabbi.conversation import clarify
from myrabbi.conversation.consent import ConsentLedger
from myrabbi.conversation.features import Clock, FeatureRouter
from myrabbi.conversation.handler import ConversationHandler, SessionProfileProvider
from myrabbi.conversation.responder import ResearchResponder
from myrabbi.conversation.state import SessionStore
from myrabbi.graph import TorahGraph
from myrabbi.hebcal.reminders import make_budget_hook
from myrabbi.library.collections import CORE_POLICY
from myrabbi.library.models import (
    Collection,
    EditionRecord,
    ProvenanceStep,
    WorkRecord,
    edition_id_for,
)
from myrabbi.library.store import LibraryStore
from myrabbi.pipeline.processor import MessageProcessor, Outcome, question_fingerprint
from myrabbi.privacy import UserDataStore, UserIdHasher
from myrabbi.profiles.crypto import FernetCipher
from myrabbi.profiles.store import ProfileStore
from myrabbi.research.engine import ResearchEngine
from myrabbi.research.roles import RoleBook
from myrabbi.retrieval.engine import Retriever
from myrabbi.retrieval.index import build_index
from myrabbi.reviewed import PinnedEvidence, ReviewedAnswer, ReviewerKey
from myrabbi.sources.license import classify_license
from myrabbi.sources.models import sha256_text
from myrabbi.transport import InboundDeduper, InboundMessage, MockWhatsAppTransport
from myrabbi.validation import Sealer
from myrabbi.verification import VersionPins
from myrabbi.verification.wiring import VerificationStack, build_stack

VT_EN = "Synthetic English Edition"
VT_HE = "Synthetic Hebrew Placeholder Edition"
PINS = VersionPins(
    corpus_version="synthetic-corpus-1",
    constitution_version="constitution-demo",
    authority_policy_version="authority-policy-demo-1",
)
MOCK_TRANSPORT_ID = "mock-whatsapp"  # in-memory: genuinely zero cost (the demo budget hook)
REVIEWER_ID = "human/SYNTHETIC-reviewer-1"
RULE = "synthetic rule: the widget is permitted on weekdays"
REVIEWED_QUESTION = "is it permitted to use a synthetic widget today"
REVIEWED_TEXT = (
    "SYNTHETIC DEMONSTRATION ANSWER (not a real ruling): in the synthetic community A, the "
    "synthetic widget is permitted on weekdays."
)

_EN = {
    "Synthetic Learning 1:1": "synthetic widgets are first described in this opening passage",
    "Synthetic Learning 1:2": "synthetic widgets are discussed further in the second passage",
    "Synthetic Learning 1:3": "a closing passage returns to synthetic widgets and their gaskets",
    "Synthetic Law 1:1": RULE,
}
_HE = {
    "Synthetic Learning 1:1": "אבג דהו זחט יכל מנס עפצ",
    "Synthetic Learning 1:2": "קרש תאב גדה וזח טיכ למנ",
}


def _edition(work: str, version: str, lang: str) -> EditionRecord:
    return EditionRecord(
        edition_id=edition_id_for("synthetic", work, version, lang),
        work_id=work,
        collection=Collection.CORE,
        provider="synthetic",
        version_title=version,
        language=lang,
        source_url="https://example.invalid/synthetic",
        license_raw="Public Domain",
        license_class=classify_license("Public Domain").value,
        upstream_object="synthetic",
        upstream_generation="1",
        upstream_md5="0",
        content_sha256="0" * 64,
        segment_count=0,
        imported_at=datetime(2026, 1, 1, tzinfo=UTC),
        provenance=(ProvenanceStep(step="synthetic", detail={}),),
    )


@dataclass(slots=True)
class DemoWorld:
    processor: MessageProcessor
    transport: MockWhatsAppTransport
    handler: ConversationHandler
    store: LibraryStore
    profiles: ProfileStore
    consent: ConsentLedger
    sessions: SessionStore
    graph: TorahGraph
    policies: PolicyBook
    roles: RoleBook
    reviewer_key: ReviewerKey
    stack: VerificationStack
    audit_path: Path
    _ids: itertools.count  # type: ignore[type-arg]
    _closers: list[Callable[[], None]]

    def close(self) -> None:
        for c in self._closers:
            c()

    def say(self, sender: str, text: str) -> list[str]:
        """Send one user message; return the bot's replies (usually one) for this turn."""
        before = len(self.transport.outbox)
        self.processor.handle(
            InboundMessage(
                provider_message_id=f"wamid.demo.{next(self._ids)}",
                sender_id=sender,
                text=text,
                received_at=datetime.now(UTC),
            )
        )
        return [m.text for m in self.transport.outbox[before:]]

    def last_outcome(self, sender: str, text: str) -> Outcome:
        return self.processor.handle(
            InboundMessage(
                provider_message_id=f"wamid.demo.{next(self._ids)}",
                sender_id=sender,
                text=text,
                received_at=datetime.now(UTC),
            )
        )


def build_world(tmp: Path | None = None, *, clock: Clock | None = None) -> DemoWorld:
    """``clock`` (timezone-aware) fixes "now" for the calendar features (sample documents)."""
    tmp = tmp or Path(tempfile.mkdtemp(prefix="myrabbi-demo-"))
    store = LibraryStore(policy=CORE_POLICY)
    for w in ("Synthetic Learning", "Synthetic Law", "Synthetic Commentary"):
        store.add_work(WorkRecord(work_id=w, en_title=w))

    def segs(src: dict[str, str]) -> list[tuple[str, str, str]]:
        return [(ref, ref.rsplit(":", 1)[0], text) for ref, text in src.items()]

    store.add_edition(
        _edition("Synthetic Learning", VT_EN, "en"),
        segs({k: v for k, v in _EN.items() if k.startswith("Synthetic Learning")}),
    )
    store.add_edition(_edition("Synthetic Learning", VT_HE, "he"), segs(_HE))
    store.add_edition(
        _edition("Synthetic Law", VT_EN, "en"),
        segs({k: v for k, v in _EN.items() if k.startswith("Synthetic Law")}),
    )
    store.add_edition(
        _edition("Synthetic Commentary", VT_EN, "en"),
        [
            (
                "Synthetic Commentary 1:1:1",
                "Synthetic Commentary 1:1",
                "a synthetic gloss on gaskets",
            )
        ],
    )
    build_index(store)
    store.raw().execute(
        "INSERT INTO relationships VALUES ("
        "'Synthetic Commentary 1:1:1','Synthetic Learning 1:2','commentary','synthetic')"
    )
    retriever = Retriever(store)

    sealer = Sealer()
    stack = build_stack(master_key=b"d" * 32, source=store, sealer=sealer, production=False)
    stack.authorizer.register_prompts(n.prompt for n in clarify.DRAFT_NEEDS)
    directory = stack.reviewers
    key = ReviewerKey.generate()
    directory.enroll(REVIEWER_ID, key.public_bytes(), topics=frozenset({"*"}), synthetic=True)
    scope = ScopeSpec(
        topic="synthetic-widgets",
        communities=frozenset({"synthetic-community-a"}),
        authority_policy_version=PINS.authority_policy_version,
    )
    reviewed = ReviewedAnswer(
        answer_id="demo-ans-1",
        version=1,
        canonical_question=REVIEWED_QUESTION,
        variants=frozenset({question_fingerprint(REVIEWED_QUESTION)}),
        text=REVIEWED_TEXT,
        evidence=(
            PinnedEvidence(
                citation=Citation(ref="Synthetic Law 1:1", version_title=VT_EN, quote=RULE),
                slice_sha256=sha256_text(RULE),
            ),
        ),
        scope=scope,
        corpus_version=PINS.corpus_version,
        review_state=ReviewState.RABBINIC_APPROVED,
        review_date="2026-12-01",
        reviewer_id=REVIEWER_ID,
        synthetic=True,
    )
    stack.library.add(
        reviewed.model_copy(update={"signature": key.sign(reviewed.signing_payload())})
    )

    graph = TorahGraph(directory)
    policies = PolicyBook(directory)
    roles = RoleBook(directory)
    engine = ResearchEngine(retriever, graph, policies, roles)

    data = UserDataStore(tmp / "user.sqlite")
    profiles = ProfileStore(data, FernetCipher([FernetCipher.generate_key()]))
    consent = ConsentLedger(tmp / "consent.jsonl")
    sessions = SessionStore()
    classifier = RuleClassifier(retriever)
    features = FeatureRouter(
        data=data,
        consent=consent,
        profiles=profiles,
        clock=clock or (lambda: datetime.now(UTC)),
        budget=make_budget_hook({MOCK_TRANSPORT_ID}),
        transport_id=MOCK_TRANSPORT_ID,
    )
    handler = ConversationHandler(
        profiles=profiles,
        data=data,
        consent=consent,
        sessions=sessions,
        retriever=retriever,
        classifier=classifier,
        graph=graph,
        features=features,
    )
    provider = SessionProfileProvider(profiles, consent, sessions)
    responder = ResearchResponder(retriever, engine, sessions, provider)
    hasher = UserIdHasher(SecretStr("d" * 40))
    transport = MockWhatsAppTransport(sealer.verifier(), hasher=hasher)
    audit_path = tmp / "audit.jsonl"
    deduper = InboundDeduper()
    processor = MessageProcessor(
        hasher=hasher,
        deduper=deduper,
        verifier=stack.verifier,
        authorizer=stack.authorizer,
        pins=PINS,
        transport=transport,
        audit=AuditLog(audit_path),
        responder=responder,
        classifier=classifier,
        profiles=provider,
        conversation=handler,
    )
    return DemoWorld(
        processor,
        transport,
        handler,
        store,
        profiles,
        consent,
        sessions,
        graph,
        policies,
        roles,
        key,
        stack,
        audit_path,
        itertools.count(1),
        [deduper.close, stack.replay.close, data.close, store.close],
    )
