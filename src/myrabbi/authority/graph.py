"""Authority graph (Phase 1, section 8): typed, evidenced, reviewable relationships.

Deliberate absences (see AUTHORITY_POLICY.md): there is NO numeric weight, rank, score or
"most authoritative" query anywhere. Relationships are facts-with-evidence plus a review
state; only ``RABBINIC_APPROVED`` ones may support a practical ruling, and that state can
only be reached with a reviewer signature checked against the trusted registry.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from myrabbi.authority.states import ReviewState, may_authorize_practical_ruling
from myrabbi.errors import FailClosedError
from myrabbi.verification.binding import VerifierKind, VerifierRegistry, canonical


class AuthorityGraphError(FailClosedError):
    """An authority-graph invariant was violated."""


class EntityKind(StrEnum):
    PERSON = "person"
    WORK = "work"
    PERIOD = "period"
    TRADITION = "tradition"
    COMMUNITY = "community"


class RelationKind(StrEnum):
    COMMENTS_ON = "comments-on"
    CODIFIES = "codifies"
    AGREES_WITH = "agrees-with"
    DISAGREES_WITH = "disagrees-with"
    ACCEPTED_BY = "accepted-by"  # a work/person documented as accepted by a community
    AUTHORITY_FOR = "authority-for"  # topic-specific, community-scoped
    SUPERSEDES = "supersedes"
    MEMBER_OF = "member-of"  # person/work -> tradition/community/period
    ESTABLISHED_MINHAG = "established-minhag"  # community -> topic (description in note)


class Entity(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    entity_id: str = Field(min_length=1)
    kind: EntityKind
    name_en: str
    name_he: str = ""
    alt_names: tuple[str, ...] = ()


class EvidenceRef(BaseModel):
    """Points at a stored segment (or states which external source supports the claim)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ref: str = Field(min_length=1)
    version_title: str = ""
    note: str = ""


class Relationship(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")  # no weight/score fields allowed

    rel_id: str = Field(min_length=1)
    kind: RelationKind
    src: str
    dst: str
    topic: str | None = None  # topic scope (AUTHORITY_FOR / ESTABLISHED_MINHAG / disputes)
    community: str | None = None  # community scope
    evidence: tuple[EvidenceRef, ...] = Field(min_length=1)
    review_state: ReviewState = ReviewState.UNVERIFIED
    reviewer_id: str | None = None
    reviewer_signature: str | None = None
    note: str = ""

    @model_validator(mode="after")
    def _scope_rules(self) -> Relationship:
        if self.kind is RelationKind.AUTHORITY_FOR and not (self.topic and self.community):
            raise ValueError("AUTHORITY_FOR requires both topic and community")
        if self.kind is RelationKind.ESTABLISHED_MINHAG and not (self.topic and self.community):
            raise ValueError("ESTABLISHED_MINHAG requires topic and community")
        if self.review_state is ReviewState.RABBINIC_APPROVED and not (
            self.reviewer_id and self.reviewer_signature
        ):
            raise ValueError("RABBINIC_APPROVED requires a signed reviewer")
        return self

    def signing_payload(self) -> bytes:
        return canonical(
            self.model_dump(mode="json", exclude={"reviewer_signature", "review_state"})
            | {"approved_state": ReviewState.RABBINIC_APPROVED.value}
        )


class AuthorityGraph:
    def __init__(self, registry: VerifierRegistry | None = None) -> None:
        self._entities: dict[str, Entity] = {}
        self._rels: dict[str, Relationship] = {}
        self._registry = registry

    # ---- writes ------------------------------------------------------------------------

    def add_entity(self, e: Entity) -> None:
        if e.entity_id in self._entities and self._entities[e.entity_id] != e:
            raise AuthorityGraphError("entity already exists with different content")
        self._entities[e.entity_id] = e

    def add_relationship(self, r: Relationship) -> None:
        for end in (r.src, r.dst):
            if end not in self._entities:
                raise AuthorityGraphError(f"unknown entity {end!r}")
        if r.rel_id in self._rels:
            raise AuthorityGraphError("relationship ids are immutable; supersede instead")
        if r.review_state is ReviewState.RABBINIC_APPROVED:
            self._check_signature(r)
        self._rels[r.rel_id] = r

    def advance(self, rel_id: str, state: ReviewState, **kw: str) -> Relationship:
        """Create the successor record for a state change (history is retained)."""
        old = self._rels[rel_id]
        if old.review_state is ReviewState.SUPERSEDED:
            raise AuthorityGraphError("superseded relationships cannot change state")
        new_id = f"{rel_id}#{len(self._history(rel_id)) + 1}"
        new = old.model_copy(update={"rel_id": new_id, "review_state": state, **kw})
        Relationship.model_validate(new.model_dump())
        if state is ReviewState.RABBINIC_APPROVED:
            self._check_signature(new)
        self._rels[rel_id] = old.model_copy(update={"review_state": ReviewState.SUPERSEDED})
        self._rels[new_id] = new
        return new

    def _history(self, rel_id: str) -> list[str]:
        return [k for k in self._rels if k.startswith(f"{rel_id}#")]

    def _check_signature(self, r: Relationship) -> None:
        if self._registry is None or not (r.reviewer_id and r.reviewer_signature):
            raise AuthorityGraphError("no registry/reviewer to verify RABBINIC_APPROVED")
        if not self._registry.verify_blob(
            r.reviewer_id, VerifierKind.HUMAN, r.signing_payload(), r.reviewer_signature
        ):
            raise AuthorityGraphError("reviewer signature invalid or reviewer not enrolled")

    # ---- reads ---------------------------------------------------------------------------

    def get(self, rel_id: str) -> Relationship | None:
        return self._rels.get(rel_id)

    def relationships(
        self, *, kind: RelationKind | None = None, entity: str | None = None
    ) -> list[Relationship]:
        out = [
            r
            for r in self._rels.values()
            if r.review_state is not ReviewState.SUPERSEDED
            and (kind is None or r.kind is kind)
            and (entity is None or entity in (r.src, r.dst))
        ]
        return sorted(out, key=lambda r: r.rel_id)  # stable id order - NOT a ranking

    def disagreements(self, entity: str) -> list[Relationship]:
        """Recorded disagreement edges only. Empty means 'none recorded', never 'none exist'."""
        return self.relationships(kind=RelationKind.DISAGREES_WITH, entity=entity)

    def approved_authorities(self, topic: str, community: str) -> list[str]:
        """Entities with a RABBINIC_APPROVED topic+community authority edge. Unordered set
        semantics (returned sorted by id for determinism); callers must not read order as rank."""
        return sorted(
            {
                r.src
                for r in self.relationships(kind=RelationKind.AUTHORITY_FOR)
                if r.topic == topic
                and r.community == community
                and may_authorize_practical_ruling(r.review_state)
            }
        )

    def entities(self) -> list[Entity]:
        return sorted(self._entities.values(), key=lambda e: e.entity_id)

    # ---- persistence (append-only JSONL) ----------------------------------------------------

    def dump(self, path: Path) -> None:
        with path.open("w", encoding="utf-8") as fh:
            for e in self.entities():
                fh.write(
                    json.dumps({"entity": e.model_dump(mode="json")}, ensure_ascii=False) + "\n"
                )
            for r in sorted(self._rels.values(), key=lambda r: r.rel_id):
                fh.write(
                    json.dumps({"relationship": r.model_dump(mode="json")}, ensure_ascii=False)
                    + "\n"
                )

    @classmethod
    def load(cls, path: Path, registry: VerifierRegistry | None = None) -> AuthorityGraph:
        g = cls(registry)
        rels: list[Relationship] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            if "entity" in d:
                g.add_entity(Entity.model_validate(d["entity"]))
            else:
                rels.append(Relationship.model_validate(d["relationship"]))
        for r in rels:
            g._rels[r.rel_id] = r
            if r.review_state is ReviewState.RABBINIC_APPROVED:
                g._check_signature(r)
        return g


def structural_commentary_edges(
    works: Iterable[tuple[str, str]], existing_works: set[str]
) -> list[tuple[str, str, str]]:
    """``(commentary_work_id, base_work_id, evidence_ref)`` for titles of the form ``X on Y``.

    Only emitted when BOTH works exist in the library, so every edge has verifiable evidence
    in the stored texts. This asserts structure ("X is catalogued as a commentary on Y"), not
    any halachic weight; it is SOURCE_VERIFIED at most.
    """
    out = []
    for work_id, first_ref in works:
        if " on " not in work_id:
            continue
        base = work_id.split(" on ", 1)[1]
        if base in existing_works:
            out.append((work_id, base, first_ref))
    return out
