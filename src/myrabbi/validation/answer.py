"""Draft models (what a generator may *propose*) and the authority-claim guard.

IMPORTANT (Phase 1 correction): nothing in this module approves anything. Phase 0's
``AnswerValidator.approve()`` only proved that quoted text exists in a stored edition; it
was never evidence that a claim is *true*, *entailed* by the quote or *applicable* to the
asker. That class has been removed. Release decisions are made by the layered
``myrabbi.verification`` package and the ``OutboundAuthorizer``.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.citations import Citation

_AUTHORITY_CLAIMS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bi\s+am\s+(a\s+|your\s+|the\s+)?(rabbi|posek|dayan|rav)\b", re.I),
    re.compile(r"\bas\s+(a|your)\s+(rabbi|posek|dayan|rav)\b", re.I),
    re.compile(r"\bi\s+(hereby\s+)?(rule|pasken|decree|decide)\s+that\b", re.I),
    re.compile(r"\b(binding|final|official)\s+(psak|ruling|halacha|halakha)\b", re.I),
    re.compile(r"\bon\s+behalf\s+of\s+(the\s+)?(beit\s+din|rabbinate|sanhedrin)\b", re.I),
    re.compile(r"אני\s+(הרב|פוסק|דיין)"),
)


def has_authority_claim(text: str) -> bool:
    return any(p.search(text) for p in _AUTHORITY_CLAIMS)


class ClaimKind(StrEnum):
    """What a claim *asserts*. The default is the most conservative non-trivial kind."""

    TEXT_ATTESTATION = "text-attestation"  # "this reference reads: <quote>"
    INTERPRETATION = "interpretation"
    PRACTICAL_RULING = "practical-ruling"
    MINHAG_PRACTICE = "minhag-practice"
    HISTORICAL = "historical"


class Claim(BaseModel):
    model_config = ConfigDict(frozen=True)

    statement: str = Field(min_length=1, max_length=2000)  # model prose: NEVER sent to users
    tradition: str = Field(min_length=1, max_length=120)  # declared authority/tradition label
    citations: tuple[Citation, ...] = ()
    kind: ClaimKind = ClaimKind.INTERPRETATION
    universal: bool = False  # claims the matter binds everyone regardless of community
    circumstances: tuple[str, ...] = ()  # circumstance tags the claim says it applies to


class DraftAnswer(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["answer", "abstain"]
    generator_id: str = Field(min_length=1)
    claims: tuple[Claim, ...] = ()
