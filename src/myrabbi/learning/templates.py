"""Fixed prompt templates. The only prose the learning layer itself ever writes.

Every template is a constant in this file (ASCII English). Slot values are source metadata
(references, edition titles), small integers, or closed-vocabulary codes; they are validated, never
repaired: a bad slot value raises ``LearningError`` and the step shows the fixed error prompt.
"""

from __future__ import annotations

import re
import unicodedata

from myrabbi.learning.models import BLANK, EditionLabel, LearningError, PromptItem
from myrabbi.validation.outbound import DISCLAIMER

TEMPLATES: dict[str, str] = {
    # navigation
    "nav.start": (
        "Starting at {ref} in {edition}. Reply: next, back, commentary, quiz me, editions, "
        "terms, progress."
    ),
    "nav.position": "You are at {ref}. Previous: {previous}. Next: {next}.",
    "nav.end_of_text": "There is no further segment after {ref} in this edition.",
    "nav.start_of_text": "There is no earlier segment before {ref} in this edition.",
    "nav.not_found": "I have no text at {ref} in the library.",
    "nav.not_displayable": "I cannot show the text at {ref}: {reason}.",
    "nav.edition_missing": "{edition} has no text at {ref}. Reply 'editions' to choose another.",
    "nav.editions_header": "Editions you may read at {ref}:",
    "nav.edition_line": "{index}. {edition} ({language}, {license})",
    "nav.editions_none": "No edition with a permitted licence is available at {ref}.",
    "nav.edition_chosen": "Edition set to {edition}.",
    "nav.edition_invalid": "That is not one of the numbered editions. Reply 'editions' first.",
    "nav.commentary_header": "Commentary pointers for {ref} (reply 'open N' to read one):",
    "nav.commentary_none": "No commentary pointers are recorded for {ref}.",
    "nav.open_invalid": "That is not one of the numbered pointers. Reply 'commentary' first.",
    "nav.plan_complete": "You have reached the end of the reading {plan} at {ref}.",
    "nav.progress": "Segments read: {read}. Last: {ref}.",
    "nav.goto_invalid": "That is not a reference I can use here. Example: {example}.",
    "nav.unknown_command": (
        "I did not understand. Reply: next, back, commentary, quiz me, editions, terms, progress."
    ),
    "nav.quiz_active": "A quiz is running. Reply 'show', 'skip' or 'stop quiz'.",
    "nav.error": "I could not complete that safely, so I am showing nothing. Please try again.",
    # track notices (fixed)
    "halacha.notice": DISCLAIMER + " This is text navigation only.",
    "gemara.structure_note": (
        "Gemara navigation shows the order of segments on each page only. It does not mark "
        "sugya boundaries or explain the discussion."
    ),
    # glossary
    "glossary.none": "No glossary entry for that term.",
    "glossary.terms_none": "No glossary terms were found in {ref}.",
    # chavruta
    "chavruta.intro": (
        "Chavruta mode: every question comes from the source text. I do not grade open answers. "
        "Reply 'show' to see the text, 'skip' for another question, 'stop quiz' to leave."
    ),
    "question.say": "What does {ref} say? Answer in your own words, then reply 'show'.",
    "question.cloze": "One word of {ref} is hidden. Reply with the missing word:",
    "question.next": "What follows {ref} in this edition? Reply 'show' to see it.",
    "question.say.reveal": "I do not grade open answers. Compare with the text of {ref}:",
    "question.cloze.match": "That matches the word in this edition.",
    "question.cloze.nomatch": "That is not the word in this edition's text. The segment reads:",
    "question.next.reveal": "The segment after {ref} is {next}:",
    "quiz.next_prompt": "Reply 'skip' for the next question or 'stop quiz' to finish.",
    "quiz.summary": "Questions asked: {asked}. Fill-in words matched: {matched} of {graded}.",
    "quiz.unavailable": "I cannot form a question from the text here.",
    # explanations (never shown; drafts go to review only)
    "explain.queued": (
        "No explanation is shown here. A draft was passed to the review queue; unreviewed "
        "explanations are never sent to users."
    ),
    "explain.unavailable": "Explanations are not available. Only source text is shown.",
}

_SLOT = re.compile(r"\{([a-z_]+)\}")
MAX_SLOT = 300


def slot_names(template_id: str) -> frozenset[str]:
    try:
        return frozenset(_SLOT.findall(TEMPLATES[template_id]))
    except KeyError as exc:
        raise LearningError(f"unknown template {template_id!r}") from exc


def _clean_slot(value: object) -> str:
    s = str(value)
    if not s or len(s) > MAX_SLOT or s != s.strip():
        raise LearningError("slot value empty, too long or padded")
    for ch in s:
        if unicodedata.category(ch)[0] == "C" or ch in "{}":
            raise LearningError("slot value contains a control, format or brace character")
    return s


def prompt(
    template_id: str,
    *,
    refs: tuple[str, ...] = (),
    label: EditionLabel | None = None,
    **slots: object,
) -> PromptItem:
    """Build a prompt from a registered template. Slot names must match exactly."""
    expected = slot_names(template_id)
    if set(slots) != expected:
        raise LearningError(f"slots for {template_id!r} must be exactly {sorted(expected)}")
    cleaned = tuple(sorted((k, _clean_slot(v)) for k, v in slots.items()))
    return PromptItem(template_id=template_id, slots=cleaned, refs=refs, edition=label)


def render_prompt(item: PromptItem) -> str:
    """The user-visible text of a prompt; re-validates so a hand-built item cannot smuggle text."""
    expected = slot_names(item.template_id)
    given = dict(item.slots)
    if set(given) != expected or len(given) != len(item.slots):
        raise LearningError("prompt slots do not match its template")
    for v in given.values():
        _clean_slot(v)
    return TEMPLATES[item.template_id].format(**given)


__all__ = ["BLANK", "TEMPLATES", "prompt", "render_prompt", "slot_names"]
