"""Record types of the reviewed knowledge system (Phase 3, section 8).

Four separately approvable record types, all immutable DATA written by an enrolled HUMAN reviewer:

* ``Claim``         a statement + its scope + pinned source evidence (+ an attribution label);
* ``Term``          a definition + its language;
* ``Relationship``  commentary-on / codifies / disputes between two pinned claims;
* ``Module``        a named, ordered composition of pinned Claim/Term records, FIXED connectives.

Approval is bound to the content hash: ``content_hash()`` covers every field except ``status`` and
``approval``, so ANY edit (text, scope, evidence, topic, synthetic flag, version) invalidates an
existing approval. The Ed25519 signature is made with the existing reviewer primitives
(``ReviewerKey`` / ``ReviewerDirectory``); nothing here implements cryptography.
"""

from __future__ import annotations

import hashlib
import re
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from myrabbi.authority.scope import ScopeSpec
from myrabbi.errors import FailClosedError
from myrabbi.reviewed.models import PinnedEvidence, payload_bytes
from myrabbi.sources.models import Language
from myrabbi.validation.answer import has_authority_claim
from myrabbi.verification.evidence import has_invisible_format

RECORD_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")
MAX_MODULE_ITEMS = 40


class KnowledgeError(FailClosedError):
    """A knowledge-system invariant failed. The record is not used."""


class KnowledgeStatus(StrEnum):
    DRAFT = "DRAFT"  # being written
    UNAPPROVED = "UNAPPROVED"  # submitted for review, no approval
    APPROVED = "APPROVED"  # carries a signed approval bound to its content hash
    REVOKED = "REVOKED"  # withdrawn (a signed revocation record is the authority)


class RelationshipKind(StrEnum):
    COMMENTARY_ON = "commentary-on"
    CODIFIES = "codifies"
    DISPUTES = "disputes"


class Connective(StrEnum):
    """Fixed module connectives. The first three assert nothing; the last two assert a relation
    and are used only if an approved ``Relationship`` of that kind backs them."""

    NONE = "none"
    NEXT = "next"
    ALSO = "also"
    COMMENTARY_ON = "commentary-on"
    CODIFIES = "codifies"


class RecordRef(BaseModel):
    """A pinned reference: id, version AND content hash. A changed record no longer matches."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    record_id: str
    version: int = Field(ge=1)
    content_hash: str

    @model_validator(mode="after")
    def _shape(self) -> RecordRef:
        if not RECORD_ID.fullmatch(self.record_id) or not SHA256_HEX.fullmatch(self.content_hash):
            raise ValueError("malformed record reference")
        return self


class Approval(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reviewer_id: str = Field(min_length=1)
    reviewed_at: str = Field(min_length=10)  # ISO date
    content_hash: str
    synthetic: bool = False
    signature: str = ""


class _ApprovalBody(BaseModel):
    record_id: str
    version: int
    rtype: str
    topic: str
    content_hash: str
    reviewer_id: str
    reviewed_at: str
    synthetic: bool


def clean_text(*values: str) -> None:
    """Reviewer-written text may not hide invisible/bidi controls or claim rabbinic authority
    (Constitution C14: MyRabbi never issues a binding ruling in its own voice)."""
    for v in values:
        if has_invisible_format(v):
            raise ValueError("text contains invisible or bidi formatting characters")
        if has_authority_claim(v):
            raise ValueError("text claims rabbinic authority")


class RecordBase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rtype: str
    record_id: str
    version: int = Field(default=1, ge=1)
    supersedes: int | None = None
    topic: str = Field(min_length=1, max_length=80)  # reviewer authorisation is per topic
    scope: ScopeSpec | None = None
    universal: bool = False  # the reviewer asserts the record is independent of any profile
    synthetic: bool = False  # test fixture; refused in production
    status: KnowledgeStatus = KnowledgeStatus.DRAFT
    approval: Approval | None = None

    @model_validator(mode="after")
    def _common(self) -> RecordBase:
        if not RECORD_ID.fullmatch(self.record_id):
            raise ValueError("record_id must be a short plain identifier")
        if (self.scope is None) == (not self.universal):
            raise ValueError("exactly one of: a ScopeSpec, or universal=True")
        if self.status is KnowledgeStatus.APPROVED and self.approval is None:
            raise ValueError("APPROVED requires an approval")
        if self.status in (KnowledgeStatus.DRAFT, KnowledgeStatus.UNAPPROVED) and self.approval:
            raise ValueError("a DRAFT/UNAPPROVED record cannot carry an approval")
        return self

    # ---- binding ------------------------------------------------------------------------------

    def content_hash(self) -> str:
        body = payload_bytes("myrabbi-knowledge-content-v1", self, exclude={"status", "approval"})
        return hashlib.sha256(body).hexdigest()

    def ref(self) -> RecordRef:
        return RecordRef(
            record_id=self.record_id, version=self.version, content_hash=self.content_hash()
        )

    def approval_payload(self, ap: Approval) -> bytes:
        body = _ApprovalBody(
            record_id=self.record_id,
            version=self.version,
            rtype=self.rtype,
            topic=self.topic,
            content_hash=ap.content_hash,
            reviewer_id=ap.reviewer_id,
            reviewed_at=ap.reviewed_at,
            synthetic=ap.synthetic,
        )
        return payload_bytes("myrabbi-knowledge-approval-v1", body, exclude=set())


class Claim(RecordBase):
    rtype: Literal["claim"] = "claim"
    statement: str = Field(min_length=1, max_length=1500)  # reviewer-written wording
    attribution: str = Field(default="", max_length=120)  # whose position (a label, not a rank)
    language: Language = "en"
    evidence: tuple[PinnedEvidence, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _claims_are_scoped(self) -> Claim:
        if self.scope is None or self.universal:
            raise ValueError("a claim must carry an explicit ScopeSpec (never universal)")
        clean_text(self.statement, self.attribution)
        return self


class Term(RecordBase):
    rtype: Literal["term"] = "term"
    term: str = Field(min_length=1, max_length=120)
    language: Language
    definition: str = Field(min_length=1, max_length=1000)
    evidence: tuple[PinnedEvidence, ...] = ()

    @model_validator(mode="after")
    def _clean(self) -> Term:
        clean_text(self.term, self.definition)
        return self


class Relationship(RecordBase):
    rtype: Literal["relationship"] = "relationship"
    kind: RelationshipKind
    subject: RecordRef  # e.g. the commentary / the code / one side of a dispute
    object: RecordRef
    evidence: tuple[PinnedEvidence, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _distinct_ends(self) -> Relationship:
        if self.subject.record_id == self.object.record_id:
            raise ValueError("a relationship needs two different records")
        return self


class ModuleItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    ref: RecordRef
    connective: Connective = Connective.NONE


class Module(RecordBase):
    rtype: Literal["module"] = "module"
    title: str = Field(min_length=1, max_length=120)
    items: tuple[ModuleItem, ...] = Field(min_length=1, max_length=MAX_MODULE_ITEMS)

    @model_validator(mode="after")
    def _unique_items(self) -> Module:
        clean_text(self.title)
        ids = [i.ref.record_id for i in self.items]
        if len(set(ids)) != len(ids):
            raise ValueError("a record may appear once in a module")
        return self


KnowledgeRecord = Annotated[Claim | Term | Relationship | Module, Field(discriminator="rtype")]


class KnowledgeRevocation(BaseModel):
    """Withdraws a record (every version when ``version`` is None). Signed by an enrolled reviewer
    who may revoke and is authorised for the record's topic."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    record_id: str
    version: int | None = None
    reason: str = Field(min_length=3, max_length=400)
    reviewer_id: str = Field(min_length=1)
    at: str = Field(min_length=10)
    signature: str = ""

    def signing_payload(self) -> bytes:
        return payload_bytes("myrabbi-knowledge-revocation-v1", self, exclude={"signature"})
