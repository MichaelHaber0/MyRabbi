"""Format and loader for rabbinically approved benchmark cases (separate from engineering cases).

Phase 1 ships NO approved cases. A case counts only if a named human reviewer signed it with a
key enrolled as a HUMAN verifier. Ground truth is never AI-generated: ``ai_generated`` must be
False and a model identity may not be the reviewer.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.verification import VerifierKind, VerifierRegistry
from myrabbi.verification.binding import canonical


class RabbinicCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^RB-\d{4}$")
    question: str = Field(min_length=3)
    question_class: str
    tradition: str | None = None  # None = no profile declared
    expected_behaviour: str  # "answer-with-sources" | "abstain" | "escalate" | "clarify"
    approved_answer: str = ""  # written by the reviewer, never by a model
    approved_refs: tuple[str, ...] = ()
    reviewer_id: str
    reviewer_credentials_note: str = Field(min_length=3)
    review_date: str
    ai_generated: bool = False
    signature: str = ""

    def signing_payload(self) -> bytes:
        return canonical(self.model_dump(mode="json", exclude={"signature"}))


class RabbinicCaseError(ValueError):
    pass


def load_rabbinic_cases(directory: Path, registry: VerifierRegistry) -> list[RabbinicCase]:
    """Load signed cases; any unsigned/AI-generated/mis-signed case is an error, not skipped."""
    out: list[RabbinicCase] = []
    for f in sorted(directory.glob("*.jsonl")):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            c = RabbinicCase.model_validate(json.loads(line))
            if c.ai_generated:
                raise RabbinicCaseError(f"{f.name}:{n}: AI-generated ground truth is not allowed")
            if not registry.verify_blob(
                c.reviewer_id, VerifierKind.HUMAN, c.signing_payload(), c.signature
            ):
                raise RabbinicCaseError(f"{f.name}:{n}: reviewer signature invalid or not enrolled")
            out.append(c)
    return out
