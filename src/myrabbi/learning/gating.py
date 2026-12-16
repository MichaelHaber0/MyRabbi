"""The single gate through which source text reaches a user.

Reuses, rather than re-implements, the existing checks:

* ``myrabbi.verification.evidence.resolve``  exact whole-segment resolution (edition match, source
  hash, ``LicensePolicy.may_quote``, invisible/bidi-character refusal, display normalisation
  ``DISPLAY_V1``);
* ``myrabbi.citations.Citation``  the 4000-character quotation bound (longer segments are
  refused, never truncated);
* ``myrabbi.sources.license.classify_license``  unknown licences are forbidden.

On top of that the learning layer allows only PUBLIC_DOMAIN / CC0 / CC-BY (``DISPLAY_CLASSES``),
so CC-BY-SA, NC, ND, proprietary, unknown and RIGHTS_HOLD editions can never be shown, whatever
policy object the port carries. Every failure is a refusal (``failure`` code); nothing is shown.
"""

from __future__ import annotations

import unicodedata

from pydantic import BaseModel, ConfigDict, ValidationError

from myrabbi.citations import Citation
from myrabbi.citations.verify import normalize_text
from myrabbi.learning.models import DISPLAY_CLASSES, EditionLabel, QuoteItem
from myrabbi.learning.port import SourcePort
from myrabbi.sources.license import LicenseClass, LicensePolicy, classify_license
from myrabbi.sources.models import SourceSegment
from myrabbi.verification.evidence import has_invisible_format, resolve

NOT_FOUND = "not-found"
EDITION_MISMATCH = "edition-mismatch"
TOO_LONG = "too-long"
LICENSE_NOT_ALLOWED = "license-not-allowed"
RIGHTS_HOLD = "rights-hold"
NOT_WHOLE_SEGMENT = "not-whole-segment"
BAD_ATTRIBUTION = "bad-attribution"
PORT_ERROR = "port-error"


class Displayable(BaseModel):
    """Either a ready ``QuoteItem`` or the code of the refusal. Exactly one is set."""

    model_config = ConfigDict(frozen=True)

    quote: QuoteItem | None = None
    failure: str | None = None


class _Single:
    """Adapts one fetched segment to the ``SegmentSource`` protocol used by ``resolve``."""

    def __init__(self, seg: SourceSegment, policy: LicensePolicy) -> None:
        self._seg = seg
        self._policy = policy

    @property
    def policy(self) -> LicensePolicy:
        return self._policy

    def get(self, ref: str, version_title: str) -> SourceSegment | None:
        s = self._seg
        return s if (s.ref, s.edition.version_title) == (ref, version_title) else None


def license_allowed(policy: LicensePolicy, raw_license: str) -> bool:
    """True iff the learning layer may show text under this licence label."""
    if "rights-hold" in raw_license.casefold():
        return False
    cls = classify_license(raw_license)
    return cls in DISPLAY_CLASSES and policy.may_quote(cls)


def _clean(s: str) -> bool:
    return bool(s) and not any(unicodedata.category(c)[0] == "C" for c in s)


def edition_label(seg: SourceSegment) -> EditionLabel | None:
    ed = seg.edition
    cls: LicenseClass = classify_license(ed.license)
    attribution = (
        f"{seg.work}, {ed.version_title} ({ed.version_source}); {ed.license}; {ed.provider}"
    )
    if not (_clean(attribution) and _clean(ed.version_title) and _clean(ed.license)):
        return None
    try:
        return EditionLabel(
            version_title=ed.version_title,
            language=ed.language,
            license_label=ed.license,
            license_class=cls,
            attribution=attribution[:600],
        )
    except ValueError:
        return None


def displayable(port: SourcePort, ref: str, version_title: str) -> Displayable:
    """Fetch ``ref`` in ``version_title`` and return it only if every check passes."""
    try:
        seg = port.fetch(ref, version_title)
    except Exception:  # a failing port is a refusal, never a partial answer
        return Displayable(failure=PORT_ERROR)
    if seg is None:
        return Displayable(failure=NOT_FOUND)
    if seg.ref != ref or seg.edition.version_title != version_title:
        return Displayable(failure=EDITION_MISMATCH)
    if "rights-hold" in seg.edition.license.casefold():
        return Displayable(failure=RIGHTS_HOLD)
    if classify_license(seg.edition.license) not in DISPLAY_CLASSES:
        return Displayable(failure=LICENSE_NOT_ALLOWED)
    display = normalize_text(seg.text)
    try:
        citation = Citation(ref=ref, version_title=version_title, quote=display)
    except ValidationError:
        return Displayable(failure=TOO_LONG)
    res = resolve(_Single(seg, port.policy), citation)
    if res.span is None:
        return Displayable(failure=res.failure.value if res.failure else NOT_FOUND)
    span = res.span
    if not span.whole_segment or span.text != display or has_invisible_format(span.text):
        return Displayable(failure=NOT_WHOLE_SEGMENT)
    label = edition_label(seg)
    if label is None:
        return Displayable(failure=BAD_ATTRIBUTION)
    return Displayable(
        quote=QuoteItem(
            ref=ref,
            work=seg.work,
            edition=label,
            text=span.text,
            segment_sha256=span.segment_sha256,
        )
    )
