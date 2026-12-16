"""Responder that feeds the VERIFIED pipeline from the research engine.

The responder only *proposes* extractive claims (whole stored segments). Everything it proposes
is re-verified by the 12 layers and rendered by the authorizer; a practical-class question gets
an empty-claim draft so the only possible release is a signed reviewed answer (or escalation).
"""

from __future__ import annotations

from myrabbi.citations import Citation
from myrabbi.classification.classes import QuestionClass
from myrabbi.conversation.state import SessionStore
from myrabbi.pipeline.processor import ProfileProvider
from myrabbi.privacy.ids import UserContext
from myrabbi.research.engine import ResearchEngine
from myrabbi.research.model import ReleaseCategory
from myrabbi.retrieval.engine import Hit, Retriever
from myrabbi.validation.answer import Claim, ClaimKind, DraftAnswer

_PRACTICAL = frozenset(
    {
        QuestionClass.ROUTINE_PRACTICAL,
        QuestionClass.COMPLEX_PRACTICAL,
        QuestionClass.MINHAG,
        QuestionClass.PERSONAL_RELIGIOUS_RULING,
    }
)
GEN_ID = "research-responder-v1"


def _claim(h: Hit) -> Claim:
    return Claim(
        statement=f"text of {h.ref}",
        tradition="source-text",
        citations=(Citation(ref=h.ref, version_title=h.version_title, quote=h.text),),
        kind=ClaimKind.TEXT_ATTESTATION,
    )


class ResearchResponder:
    def __init__(
        self,
        retriever: Retriever,
        engine: ResearchEngine,
        sessions: SessionStore,
        profiles: ProfileProvider,
    ) -> None:
        self._r, self._e, self._s, self._p = retriever, engine, sessions, profiles

    def respond(self, ctx: UserContext, text: str) -> DraftAnswer:
        s = self._s.get(ctx)
        qclass = s.last_class or QuestionClass.UNCLASSIFIED
        parse = self._r.parse_ref(text)
        if parse.canonical_ref:
            hits = self._r.lookup_ref(parse.canonical_ref)
            if s.prefer_hebrew:
                s.prefer_hebrew = False
                he = [h for h in hits if h.language == "he"]
                hits = he or []
            if not hits:
                return DraftAnswer(kind="abstain", generator_id=GEN_ID)
            if s.keep_refs:
                s.keep_refs = False
            else:
                s.last_refs = tuple((h.ref, h.version_title) for h in hits)
            return DraftAnswer(
                kind="answer", generator_id=GEN_ID, claims=tuple(_claim(h) for h in hits[:3])
            )
        if qclass in _PRACTICAL:
            # No retrieval: the verifier/authorizer will release only a signed reviewed answer.
            return DraftAnswer(
                kind="answer",
                generator_id=GEN_ID,
                claims=(
                    Claim(
                        statement="reviewed-library lookup",
                        tradition="reviewed-library",
                        kind=ClaimKind.PRACTICAL_RULING,
                    ),
                ),
            )
        d = self._e.run(text, qclass=qclass, profile=self._p.snapshot_for(ctx), topic=s.last_topic)
        if d.category is not ReleaseCategory.RESEARCH_DOSSIER:
            return DraftAnswer(kind="abstain", generator_id=GEN_ID)
        s.last_refs = tuple((p.ref, p.version_title) for p in d.passages)
        claims = tuple(
            Claim(
                statement=f"text of {p.ref}",
                tradition="source-text",
                citations=(Citation(ref=p.ref, version_title=p.version_title, quote=p.text),),
                kind=ClaimKind.TEXT_ATTESTATION,
            )
            for p in d.passages
        )
        return DraftAnswer(kind="answer", generator_id=GEN_ID, claims=claims)
