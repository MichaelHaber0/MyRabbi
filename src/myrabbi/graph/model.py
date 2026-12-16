"""Node/edge records of the Torah Intelligence Graph. Immutable, no weights or ranks."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from myrabbi.authority.states import ReviewState
from myrabbi.reviewed.models import payload_bytes


class NodeKind(StrEnum):
    VERSE = "verse"
    MISHNAH = "mishnah"
    TALMUD_DISCUSSION = "talmud-discussion"
    TALMUD_ARGUMENT = "talmud-argument"
    TALMUD_QUESTION = "talmud-question"
    TALMUD_REJECTED_OPINION = "talmud-rejected-opinion"
    TALMUD_CONCLUSION = "talmud-conclusion"
    RISHON = "rishon"
    ACHARON = "acharon"
    CODIFICATION = "codification"
    RESPONSUM = "responsum"
    MINHAG = "minhag"
    CONTEMPORARY_AUTHORITY = "contemporary-authority"
    COMMUNITY_PRACTICE = "community-practice"
    OTHER = "other"


class EdgeKind(StrEnum):
    COMMENTS_ON = "comments_on"
    INTERPRETS = "interprets"
    CITES = "cites"
    QUESTIONS = "questions"
    ANSWERS = "answers"
    AGREES_WITH = "agrees_with"
    DISAGREES_WITH = "disagrees_with"
    REJECTS = "rejects"
    QUALIFIES = "qualifies"
    CODIFIES = "codifies"
    APPLIES_UNDER = "applies_under"
    EXCEPTION_TO = "exception_to"
    SUPERSEDES = "supersedes"
    RECORDS_CUSTOM = "records_custom"
    ACCEPTED_BY_COMMUNITY = "accepted_by_community"


# Kinds an automated import of a catalogue may assert. Everything else is a judgement about what
# a text MEANS and needs a proposer + a human reviewer.
STRUCTURAL_KINDS: frozenset[EdgeKind] = frozenset({EdgeKind.COMMENTS_ON, EdgeKind.CITES})


class Origin(StrEnum):
    IMPORTED_STRUCTURAL = "imported-structural"  # from a catalogue/link table, no interpretation
    PROPOSED_BY_MODEL = "proposed-by-model"  # AI suggestion: never approved without a human
    PROPOSED_BY_HUMAN = "proposed-by-human"  # a person (reviewer/editor) asserts it


class SupportRef(BaseModel):
    """Exact supporting text: ref + edition + the sha256 of the quoted slice."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ref: str = Field(min_length=1)
    version_title: str = Field(min_length=1)
    slice_sha256: str = Field(min_length=64, max_length=64)
    note: str = ""


class Node(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    node_id: str = Field(min_length=1)
    kind: NodeKind
    ref: str | None = None  # canonical text reference when the node is a text
    label: str = ""
    entity_id: str | None = None  # link to the authority-graph entity (person/work), if any


class Edge(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")  # no weight/score fields

    edge_id: str = Field(min_length=1)
    version: int = Field(default=1, ge=1)
    kind: EdgeKind
    src: str
    dst: str
    origin: Origin
    origin_detail: str = ""  # e.g. importer name + source table; never message text
    support: tuple[SupportRef, ...] = Field(min_length=1)
    review_state: ReviewState = ReviewState.UNVERIFIED
    topic: str | None = None
    community: str | None = None
    condition: str = (
        ""  # applies_under / exception_to: the stated condition, in the reviewer's words
    )
    reviewer_id: str | None = None
    reviewer_signature: str | None = None
    note: str = ""

    @model_validator(mode="after")
    def _invariants(self) -> Edge:
        structural = self.kind in STRUCTURAL_KINDS
        if self.origin is Origin.IMPORTED_STRUCTURAL and not structural:
            raise ValueError("an import may only assert structural edge kinds")
        if self.origin is Origin.IMPORTED_STRUCTURAL and self.review_state not in (
            ReviewState.UNVERIFIED,
            ReviewState.SOURCE_VERIFIED,
        ):
            raise ValueError("imported structural edges are at most SOURCE_VERIFIED")
        if self.kind in (EdgeKind.APPLIES_UNDER, EdgeKind.EXCEPTION_TO) and not self.condition:
            raise ValueError(f"{self.kind.value} requires an explicit condition")
        if (
            self.kind in (EdgeKind.RECORDS_CUSTOM, EdgeKind.ACCEPTED_BY_COMMUNITY)
            and not self.community
        ):
            raise ValueError(f"{self.kind.value} requires a community")
        if self.review_state is ReviewState.RABBINIC_APPROVED:
            if self.origin is Origin.IMPORTED_STRUCTURAL:
                raise ValueError("structural imports cannot be rabbinic-approved")
            if not (self.reviewer_id and self.reviewer_signature):
                raise ValueError("RABBINIC_APPROVED requires a signed human reviewer")
        return self


def edge_signing_payload(edge: Edge) -> bytes:
    """What a reviewer signs: everything except the signature and review bookkeeping fields."""
    return payload_bytes(
        "myrabbi/graph-edge/v1",
        edge,
        exclude={"reviewer_signature", "review_state", "reviewer_id", "note", "version"},
    )
