"""SYNTHETIC reviewers and records for the knowledge tests. Nothing here is a real approval:
keys are generated in-process, texts are marked, and no record is shipped outside the tests."""

from __future__ import annotations

from typing import Any

from myrabbi.authority.scope import ProfileSnapshot, ScopeSpec
from myrabbi.citations import Citation
from myrabbi.knowledge import (
    Claim,
    Connective,
    KnowledgeStore,
    Module,
    ModuleItem,
    Relationship,
    RelationshipKind,
    Term,
    approve,
)
from myrabbi.knowledge.models import RecordBase
from myrabbi.reviewed import PinnedEvidence, ReviewerDirectory, ReviewerKey
from myrabbi.sources.models import sha256_text
from tests.conftest import PINS
from tests.reviewed_helpers import DATE as DATE
from tests.reviewed_helpers import enroll as enroll
from tests.reviewed_helpers import scope as scope

POLICY = PINS.authority_policy_version
ED = "Synthetic Edition"
PROFILE = ProfileSnapshot.build(
    version="1",
    traditions=frozenset({"synthetic-t"}),
    authorities=frozenset({"synthetic-posek-a"}),
)
OTHER_PROFILE = ProfileSnapshot.build(
    version="1",
    traditions=frozenset({"synthetic-t"}),
    authorities=frozenset({"synthetic-posek-b"}),
)
EMPTY_PROFILE = ProfileSnapshot.build(version="1")


def evidence(text: str = "synthetic source words", ref: str = "TestFixture Law 1:1") -> Any:
    return PinnedEvidence(
        citation=Citation(ref=ref, version_title=ED, quote=text), slice_sha256=sha256_text(text)
    )


class World:
    """A reviewer directory, one enrolled reviewer, and a store. ``production=True`` builds the
    strict variant with a NON-synthetic test reviewer (still a generated test key)."""

    def __init__(
        self, *, production: bool = False, topics: frozenset[str] = frozenset({"*"})
    ) -> None:
        self.production = production
        self.synthetic = not production
        self.dir = ReviewerDirectory(production=production)
        self.rid = "reviewer-1"
        self.key: ReviewerKey = enroll(self.dir, self.rid, topics=topics, synthetic=self.synthetic)
        self.store = KnowledgeStore(self.dir, production=production)

    def mark(self, text: str) -> str:
        return f"[{'SYNTHETIC' if self.synthetic else 'TEST-FIXTURE'}] {text}"

    def sign(self, rec: Any) -> Any:
        return approve(rec, key=self.key, reviewer_id=self.rid, reviewed_at=DATE)

    def claim(
        self,
        cid: str,
        statement: str = "widgets are discussed",
        *,
        attribution: str = "",
        version: int = 1,
        supersedes: int | None = None,
        sc: ScopeSpec | None = None,
        approved: bool = True,
        add: bool = True,
        **kw: Any,
    ) -> Claim:
        c = Claim(
            record_id=cid,
            version=version,
            supersedes=supersedes,
            topic="synthetic-topic",
            scope=sc or scope(),
            statement=self.mark(statement),
            attribution=attribution,
            evidence=(evidence(),),
            synthetic=self.synthetic,
            **kw,
        )
        return self._finish(c, approved, add)

    def term(
        self,
        tid: str,
        term: str = "widget",
        definition: str = "a synthetic thing",
        *,
        approved: bool = True,
        add: bool = True,
        **kw: Any,
    ) -> Term:
        t = Term(
            record_id=tid,
            topic="synthetic-topic",
            universal=True,
            term=term,
            language="en",
            definition=self.mark(definition),
            synthetic=self.synthetic,
            **kw,
        )
        return self._finish(t, approved, add)

    def rel(
        self,
        rid: str,
        kind: RelationshipKind,
        subject: RecordBase,
        obj: RecordBase,
        *,
        approved: bool = True,
        add: bool = True,
        sc: ScopeSpec | None = None,
        **kw: Any,
    ) -> Relationship:
        r = Relationship(
            record_id=rid,
            topic="synthetic-topic",
            universal=sc is None,
            scope=sc,
            kind=kind,
            subject=subject.ref(),
            object=obj.ref(),
            evidence=(evidence(),),
            synthetic=self.synthetic,
            **kw,
        )
        return self._finish(r, approved, add)

    def module(
        self,
        mid: str,
        items: list[tuple[RecordBase, Connective]],
        *,
        title: str = "Synthetic module",
        approved: bool = True,
        add: bool = True,
    ) -> Module:
        m = Module(
            record_id=mid,
            topic="synthetic-topic",
            universal=True,
            title=self.mark(title),
            items=tuple(ModuleItem(ref=r.ref(), connective=c) for r, c in items),
            synthetic=self.synthetic,
        )
        return self._finish(m, approved, add)

    def _finish[R: RecordBase](self, rec: R, approved: bool, add: bool) -> R:
        if approved:
            rec = self.sign(rec)
        if add:
            self.store.add(rec)  # type: ignore[arg-type]
        return rec

    def close(self) -> None:
        self.store.close()
