"""Typed results of composition: a ``Composition`` of attributed fragments, or an ``Abstain``.

There is NO free-text path. Every character of ``Composition.text`` belongs to a ``Fragment``
that is either (a) the verbatim value of one named field of one approved record, or (b) one of
the fixed ``TEMPLATES`` below. Templates have no slots: the only variable text is whole record
fields, so the validator can prove exact reconstruction.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.knowledge.models import RecordRef

TEMPLATES: dict[str, str] = {
    "sep.paragraph": "\n\n",
    "conn.next": "Next: ",
    "conn.also": "Also: ",
    "conn.commentary_on": "As a commentary on the preceding record: ",
    "conn.codifies": "As codifying the preceding record: ",
    "source.open": " [Source: ",
    "source.sep": "; ",
    "source.paren_open": " (",
    "source.paren_close": ")",
    "source.close": "]",
    "term.sep": ": ",
    "dispute.intro": (
        "The sources recorded here give more than one position. The order shown is not a "
        "ranking, and this tool does not choose between them."
    ),
    "dispute.one": "One position",
    "dispute.another": "Another position",
    "dispute.attr_open": " (as attributed to ",
    "dispute.attr_close": ")",
    "dispute.colon": ": ",
}

MAX_OUTPUT_CHARS = 12000


class AbstainReason(StrEnum):
    NOTHING_SELECTED = "nothing-selected"
    TOO_MANY_RECORDS = "too-many-records"
    BAD_RECORD_ID = "bad-record-id"
    MISSING_RECORD = "missing-record"
    REVOKED = "revoked"
    UNAPPROVED = "unapproved"
    INVALID_APPROVAL = "invalid-approval"  # edited content, bad signature, revoked key, ...
    SYNTHETIC_IN_PRODUCTION = "synthetic-in-production"
    SUPERSEDED = "superseded"
    WRONG_RECORD_KIND = "wrong-record-kind"
    OUT_OF_SCOPE = "out-of-scope"
    NEEDS_PROFILE_INFO = "needs-profile-info"
    STALE_POLICY = "stale-policy"
    DISPUTE_COUNTERPART_NOT_SELECTED = "dispute-counterpart-not-selected"
    PINNED_RECORD_CHANGED = "pinned-record-changed"
    NEEDS_CONNECTING_CLAIM = "needs-connecting-claim"
    MODULE_INVALID = "module-invalid"
    TOO_LARGE = "too-large"
    VALIDATION_FAILED = "validation-failed"
    INTERNAL_ERROR = "internal-error"


class Abstain(BaseModel):
    """Why nothing was composed. Only codes and (regex-valid) record ids; never free text."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["abstain"] = "abstain"
    reason: AbstainReason
    record_ids: tuple[str, ...] = ()
    needs: tuple[str, ...] = ()
    codes: tuple[str, ...] = ()


class Fragment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["record", "template"]
    text: str
    record_id: str  # every fragment is attributed to a record
    version: int = Field(ge=1)
    field: str | None = None  # kind == "record": which field of the record this text is
    template_id: str | None = None  # kind == "template"


class Composition(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["composition"] = "composition"
    text: str
    fragments: tuple[Fragment, ...] = Field(min_length=1)
    refs: tuple[RecordRef, ...]  # every record cited, pinned (id, version, content hash)
    disputed: tuple[tuple[str, ...], ...] = ()  # groups of claim ids presented as disputed
