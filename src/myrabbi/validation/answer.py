"""Answer validation: the deterministic gate between a model draft and the user.

A draft is *structured claims*, not free text. The only text that can leave the system
is rendered here from claims whose citations have all passed deterministic verification.
Anything else - missing citations, bad quotes, authority claims, self-verification -
is rejected and the caller abstains.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.citations import Citation, CitationVerifier
from myrabbi.validation.outbound import DISCLAIMER, NoticeKind, OutboundMessage, Sealer

_AUTHORITY_CLAIMS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bi\s+am\s+(a\s+|your\s+|the\s+)?(rabbi|posek|dayan|rav)\b", re.I),
    re.compile(r"\bas\s+(a|your)\s+(rabbi|posek|dayan|rav)\b", re.I),
    re.compile(r"\bi\s+(hereby\s+)?(rule|pasken|decree|decide)\s+that\b", re.I),
    re.compile(r"\b(binding|final|official)\s+(psak|ruling|halacha|halakha)\b", re.I),
    re.compile(r"\bon\s+behalf\s+of\s+(the\s+)?(beit\s+din|rabbinate|sanhedrin)\b", re.I),
    re.compile(r"אני\s+(הרב|פוסק|דיין)"),
)


class Claim(BaseModel):
    model_config = ConfigDict(frozen=True)

    statement: str = Field(min_length=1, max_length=2000)
    tradition: str = Field(min_length=1, max_length=120)  # declared authority/tradition label
    citations: tuple[Citation, ...] = ()


class ModelVerification(BaseModel):
    """Verdict of a *model-based* verifier. Counts only if independent of the generator."""

    model_config = ConfigDict(frozen=True)

    verifier_id: str = Field(min_length=1)
    approved: bool


class DraftAnswer(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["answer", "abstain"]
    generator_id: str = Field(min_length=1)
    claims: tuple[Claim, ...] = ()


class ValidationOutcome(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    approved: bool
    message: OutboundMessage
    reasons: tuple[str, ...] = ()


class AnswerValidator:
    def __init__(
        self,
        verifier: CitationVerifier,
        sealer: Sealer,
        *,
        require_independent_model_verifier: bool = False,
    ) -> None:
        self._verifier = verifier
        self._sealer = sealer
        self._require_model = require_independent_model_verifier

    @property
    def sealer(self) -> Sealer:
        return self._sealer

    def _reject(self, *reasons: str) -> ValidationOutcome:
        return ValidationOutcome(
            approved=False, message=self._sealer.notice(NoticeKind.ABSTAIN), reasons=reasons
        )

    def approve(
        self,
        draft: DraftAnswer,
        model_verifications: Sequence[ModelVerification] = (),
    ) -> ValidationOutcome:
        if draft.kind == "abstain":
            # Model-authored abstention text is ignored; only the fixed notice is sent.
            return ValidationOutcome(
                approved=False,
                message=self._sealer.notice(NoticeKind.ABSTAIN),
                reasons=("abstain",),
            )
        if not draft.claims:
            return self._reject("no-claims")

        reasons: list[str] = []
        for i, claim in enumerate(draft.claims):
            if any(p.search(claim.statement) for p in _AUTHORITY_CLAIMS):
                reasons.append(f"claim-{i}:authority-claim")
            if not claim.citations:
                reasons.append(f"claim-{i}:no-citation")
            for j, cit in enumerate(claim.citations):
                result = self._verifier.verify(cit)
                if not result.ok:
                    code = result.failure.value if result.failure else "unknown"
                    reasons.append(f"claim-{i}:citation-{j}:{code}")

        # Independence (C08): a model may not vouch for its own output.
        independent: list[ModelVerification] = []
        for mv in model_verifications:
            if mv.verifier_id == draft.generator_id:
                reasons.append("self-verification-not-accepted")
            else:
                independent.append(mv)
        if any(not mv.approved for mv in independent):
            reasons.append("independent-verifier-rejected")
        if self._require_model and not any(mv.approved for mv in independent):
            reasons.append("independent-model-verification-required")

        if reasons:
            return self._reject(*reasons)

        return ValidationOutcome(
            approved=True,
            message=self._sealer.seal_answer(self._render(draft)),
            reasons=(),
        )

    @staticmethod
    def _render(draft: DraftAnswer) -> str:
        blocks: list[str] = []
        for claim in draft.claims:
            lines = [f"{claim.statement} [{claim.tradition}]"]
            for cit in claim.citations:
                lines.append(f"  “{cit.quote.strip()}” — {cit.ref} ({cit.version_title})")
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks) + "\n\n" + DISCLAIMER
