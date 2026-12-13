"""License classification and policy.

Fail-closed rules:
* Unrecognised license strings classify as ``UNKNOWN`` and are never allowed.
* The default policy is deliberately conservative: only public-domain/CC0/CC-BY.
  ShareAlike, NonCommercial and NoDerivatives licenses are excluded by default pending a human
  legal decision (see DECISIONS.md D-006, BLOCKERS.md B-004). This is NOT legal advice.
* Policy is per *edition* (text-level), never per work.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class LicenseClass(StrEnum):
    PUBLIC_DOMAIN = "public-domain"
    CC0 = "cc0"
    CC_BY = "cc-by"
    CC_BY_SA = "cc-by-sa"
    CC_BY_NC = "cc-by-nc"
    CC_BY_NC_SA = "cc-by-nc-sa"
    CC_BY_ND = "cc-by-nd"
    PROPRIETARY = "proprietary"
    UNKNOWN = "unknown"


# Order matters: more specific patterns first.
_PATTERNS: tuple[tuple[re.Pattern[str], LicenseClass], ...] = (
    (
        re.compile(r"\bcc[- ]?by[- ]?nc[- ]?sa\b|attribution-noncommercial-sharealike", re.I),
        LicenseClass.CC_BY_NC_SA,
    ),
    (re.compile(r"\bcc[- ]?by[- ]?nc\b|attribution-noncommercial", re.I), LicenseClass.CC_BY_NC),
    (re.compile(r"\bcc[- ]?by[- ]?nd\b|attribution-noderivs", re.I), LicenseClass.CC_BY_ND),
    (re.compile(r"\bcc[- ]?by[- ]?sa\b|attribution-sharealike", re.I), LicenseClass.CC_BY_SA),
    (re.compile(r"\bcc[- ]?by\b|\battribution\b", re.I), LicenseClass.CC_BY),
    (re.compile(r"\bcc0\b|cc[- ]?zero", re.I), LicenseClass.CC0),
    (re.compile(r"^\s*(public[- ]domain|pd)\s*$", re.I), LicenseClass.PUBLIC_DOMAIN),
    (
        re.compile(r"copyright|all rights reserved|proprietary|permission", re.I),
        LicenseClass.PROPRIETARY,
    ),
)


def classify_license(raw: str | None) -> LicenseClass:
    if raw is None or not raw.strip():
        return LicenseClass.UNKNOWN
    for pattern, cls in _PATTERNS:
        if pattern.search(raw):
            return cls
    return LicenseClass.UNKNOWN


# CC-BY-SA is excluded by default: whether a chunked/embedded/paraphrased corpus is a
# share-alike "adaptation" is an unresolved legal question (DECISIONS D-006, BLOCKERS B-004).
DEFAULT_STORABLE: frozenset[LicenseClass] = frozenset(
    {LicenseClass.PUBLIC_DOMAIN, LicenseClass.CC0, LicenseClass.CC_BY}
)


class LicensePolicy(BaseModel):
    """Which license classes may be stored/indexed and quoted verbatim in replies."""

    model_config = ConfigDict(frozen=True)

    storable: frozenset[LicenseClass] = DEFAULT_STORABLE
    quotable: frozenset[LicenseClass] = DEFAULT_STORABLE

    @classmethod
    def from_classes(cls, storable: Iterable[LicenseClass]) -> LicensePolicy:
        s = frozenset(storable)
        return cls(storable=s, quotable=s)

    def may_store(self, license_class: LicenseClass) -> bool:
        return license_class != LicenseClass.UNKNOWN and license_class in self.storable

    def may_quote(self, license_class: LicenseClass) -> bool:
        return license_class != LicenseClass.UNKNOWN and license_class in self.quotable
