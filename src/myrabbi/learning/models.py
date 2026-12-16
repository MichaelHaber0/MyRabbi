"""Typed items a learning session may show to a user (Phase 3, section 7).

A learning output can contain ONLY these item kinds, and nothing else:

* ``QuoteItem``     a verbatim source segment from a licence-permitted edition, with attribution;
* ``PromptItem``    a navigation/chavruta prompt rendered from a FIXED template (``templates.py``);
* ``PointerItem``   a pointer (reference + work + edition) to a recorded commentary;
* ``GlossaryItem``  a term-variant entry marked "engineering glossary, not rabbi reviewed";
* ``QuestionItem``  a chavruta question built from a source segment (one word may be masked).

Anything that is generated or educational prose is an ``InternalDraft`` (``drafts.py``). It has no
place in this union, so a ``LearningOutput`` cannot carry one and the renderer refuses it.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from myrabbi.errors import FailClosedError
from myrabbi.sources.license import LicenseClass, classify_license
from myrabbi.sources.models import Language
from myrabbi.verification.evidence import has_invisible_format

GLOSSARY_LABEL = "engineering glossary, not rabbi reviewed"
BLANK = "____"

# The learning layer never shows text from other licence classes, even if a caller hands it a
# looser ``LicensePolicy``: CC-BY-SA stays blocked (D-025, B-014), NC/ND/proprietary/unknown never.
DISPLAY_CLASSES: frozenset[LicenseClass] = frozenset(
    {LicenseClass.PUBLIC_DOMAIN, LicenseClass.CC0, LicenseClass.CC_BY}
)


class LearningError(FailClosedError):
    """A learning-layer invariant failed. Nothing is shown to the user."""


class Track(StrEnum):
    CHUMASH = "chumash"
    MISHNAH = "mishnah"
    GEMARA = "gemara"
    HALACHA = "halacha"


class QuestionKind(StrEnum):
    SAY = "say"  # "What does <ref> say?"  Open; never graded by us; the text is then revealed
    CLOZE = "cloze"  # one word of the stored text is masked; graded by exact match with the source
    NEXT_SEGMENT = "next-segment"  # "What follows <ref>?"  The following segment is revealed


class EditionLabel(BaseModel):
    """Which edition a piece of text came from, under which licence, and how to credit it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version_title: str = Field(min_length=1, max_length=300)
    language: Language
    license_label: str = Field(min_length=1, max_length=300)  # as asserted by the provider
    license_class: LicenseClass
    attribution: str = Field(min_length=1, max_length=600)

    @model_validator(mode="after")
    def _licence_is_displayable(self) -> EditionLabel:
        if self.license_class not in DISPLAY_CLASSES:
            raise ValueError("licence class may not be shown by the learning layer")
        if classify_license(self.license_label) is not self.license_class:
            raise ValueError("licence label and class disagree")
        return self


class QuoteItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["quote"] = "quote"
    ref: str = Field(min_length=1, max_length=300)
    work: str = Field(min_length=1, max_length=300)
    edition: EditionLabel
    text: str = Field(min_length=1)  # the whole segment, verbatim (display normalisation only)
    segment_sha256: str = Field(min_length=64, max_length=64)

    @model_validator(mode="after")
    def _clean_text(self) -> QuoteItem:
        if has_invisible_format(self.text):
            raise ValueError("quotation contains invisible formatting characters")
        return self


class PromptItem(BaseModel):
    """Text comes from ``TEMPLATES[template_id]`` with validated slot values; never from a model."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["prompt"] = "prompt"
    template_id: str = Field(min_length=1, max_length=60)
    slots: tuple[tuple[str, str], ...] = ()
    refs: tuple[str, ...] = ()
    edition: EditionLabel | None = None


class PointerItem(BaseModel):
    """Points at a commentary segment. It is a pointer only; the text is shown by ``open N``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["commentary-pointer"] = "commentary-pointer"
    index: int = Field(ge=1, le=99)
    ref: str = Field(min_length=1, max_length=300)
    work_id: str = Field(min_length=1, max_length=300)
    edition: EditionLabel


class GlossaryItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["glossary"] = "glossary"
    group_id: str = Field(min_length=1, max_length=80)
    variants: tuple[str, ...] = Field(min_length=1, max_length=12)
    label: str = GLOSSARY_LABEL
    refs: tuple[str, ...] = ()  # the segment in which the term was found, if any

    @model_validator(mode="after")
    def _label_is_fixed(self) -> GlossaryItem:
        if self.label != GLOSSARY_LABEL:
            raise ValueError("glossary entries must carry the fixed engineering-glossary label")
        return self


class QuestionItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["question"] = "question"
    question_kind: QuestionKind
    template_id: str
    ref: str = Field(min_length=1, max_length=300)
    edition: EditionLabel
    masked_text: str | None = None  # CLOZE only: the segment with exactly one word replaced

    @model_validator(mode="after")
    def _cloze_has_one_blank(self) -> QuestionItem:
        if self.question_kind is QuestionKind.CLOZE:
            if self.masked_text is None or self.masked_text.count(BLANK) != 1:
                raise ValueError("a cloze question needs exactly one blank")
        elif self.masked_text is not None:
            raise ValueError("only cloze questions carry masked text")
        return self


OutputItem = Annotated[
    QuoteItem | PromptItem | PointerItem | GlossaryItem | QuestionItem,
    Field(discriminator="kind"),
]


class LearningOutput(BaseModel):
    """Everything one step may say to the user. Typed so that nothing else can be added."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    items: tuple[OutputItem, ...] = ()

    def refs(self) -> tuple[str, ...]:
        out: list[str] = []
        for it in self.items:
            if isinstance(it, (QuoteItem, PointerItem, QuestionItem)):
                out.append(it.ref)
            elif isinstance(it, (PromptItem, GlossaryItem)):
                out.extend(it.refs)
        return tuple(dict.fromkeys(out))

    def quotes(self) -> tuple[QuoteItem, ...]:
        return tuple(i for i in self.items if isinstance(i, QuoteItem))
