"""The twelve verification layers and their machine-readable verdicts.

Verdict semantics (Phase 1 directive, section 2):

* ``PASS``            - a trusted checker positively established the property.
* ``FAIL``            - the property is violated. Always blocks release.
* ``UNKNOWN``         - the system cannot establish the property. Blocks a *definitive* answer.
* ``NOT_APPLICABLE``  - only with an explicit, registered, rule-based justification
                        (``na_rule_id``); a free-text excuse is not accepted.

Nothing here is a semantic check. Layers 4-11 can only be PASS through (a) a structural
rule that makes the property trivially true (e.g. the text shown IS the requested
reference), or (b) a recorded human (rabbinic) review. Substring matching, model
agreement and confidence scores never produce a PASS for those layers.
"""

from __future__ import annotations

from enum import IntEnum, StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Layer(IntEnum):
    SOURCE_AUTHENTICITY = 1
    EDITION_AUTHENTICITY = 2
    QUOTATION_FIDELITY = 3
    CITATION_RELEVANCE = 4
    CLAIM_ENTAILMENT = 5
    CONTEXT_COMPLETENESS = 6
    AUTHORITY_APPLICABILITY = 7
    MINHAG_APPLICABILITY = 8
    EXCEPTION_DETECTION = 9
    CONTRADICTORY_EVIDENCE = 10
    QUESTION_APPLICABILITY = 11
    OUTBOUND_AUTHORIZATION = 12


class Status(StrEnum):
    PASS = "PASS"  # noqa: S105 - a verdict label, not a credential
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


# Layers whose failure or unknown state blocks *any* source-based release, not only
# definitive answers: without them we cannot even say the quotation is real.
FOUNDATION_LAYERS: frozenset[Layer] = frozenset(
    {Layer.SOURCE_AUTHENTICITY, Layer.EDITION_AUTHENTICITY, Layer.QUOTATION_FIDELITY}
)

CHECKED_LAYERS: tuple[Layer, ...] = tuple(
    layer for layer in Layer if layer is not Layer.OUTBOUND_AUTHORIZATION
)


class NARule(BaseModel):
    """A registered, rule-based justification for NOT_APPLICABLE. Closed registry."""

    model_config = ConfigDict(frozen=True)

    rule_id: str
    layers: frozenset[Layer]
    description: str


# The ONLY legal reasons a layer may be NOT_APPLICABLE. Adding one is a code change that
# goes through review; a checker cannot invent one at runtime.
NA_RULES: dict[str, NARule] = {
    r.rule_id: r
    for r in (
        NARule(
            rule_id="NO_PRACTICAL_RULING_ASSERTED",
            layers=frozenset(
                {
                    Layer.AUTHORITY_APPLICABILITY,
                    Layer.MINHAG_APPLICABILITY,
                    Layer.EXCEPTION_DETECTION,
                    Layer.CONTRADICTORY_EVIDENCE,
                }
            ),
            description=(
                "The output is a verbatim text quotation labelled as such; it asserts no "
                "halachic ruling, authority or practice, so these layers have no subject."
            ),
        ),
        NARule(
            rule_id="CLAIM_IS_THE_QUOTATION",
            layers=frozenset({Layer.CITATION_RELEVANCE, Layer.CLAIM_ENTAILMENT}),
            description=(
                "The only claim made is 'this reference reads <verbatim text>', rendered "
                "by the system from verified offsets; the claim is identical to its evidence."
            ),
        ),
        NARule(
            rule_id="REVIEWED_ANSWER_LIBRARY",
            layers=frozenset({Layer.MINHAG_APPLICABILITY}),
            description="A recorded rabbinic review covers minhag scope for this answer.",
        ),
    )
}


class LayerVerdict(BaseModel):
    model_config = ConfigDict(frozen=True)

    layer: Layer
    status: Status
    reason_code: str = Field(min_length=1, max_length=80)
    verifier_id: str = Field(min_length=1)
    na_rule_id: str | None = None
    evidence_refs: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _na_needs_registered_rule(self) -> LayerVerdict:
        if self.status is Status.NOT_APPLICABLE:
            rule = NA_RULES.get(self.na_rule_id or "")
            if rule is None:
                raise ValueError("NOT_APPLICABLE requires a registered na_rule_id")
            if self.layer not in rule.layers:
                raise ValueError(f"NA rule {rule.rule_id} does not cover layer {self.layer.name}")
        elif self.na_rule_id is not None:
            raise ValueError("na_rule_id is only valid with NOT_APPLICABLE")
        return self

    @property
    def passes(self) -> bool:
        return self.status in (Status.PASS, Status.NOT_APPLICABLE)


def verdict(
    layer: Layer,
    status: Status,
    reason: str,
    verifier_id: str,
    *,
    na_rule: str | None = None,
    refs: tuple[str, ...] = (),
) -> LayerVerdict:
    return LayerVerdict(
        layer=layer,
        status=status,
        reason_code=reason,
        verifier_id=verifier_id,
        na_rule_id=na_rule,
        evidence_refs=refs,
    )
