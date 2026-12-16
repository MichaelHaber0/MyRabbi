"""Plain-text rendering of a ``LearningOutput`` in WhatsApp-sized chunks.

* Prompts are rendered from their fixed templates; quotes carry reference, edition and attribution.
* A long quotation is split ONLY at whitespace (or, if a single token exceeds the budget, between
  graphemes) and every part repeats the header and attribution, so each chunk is self-contained
  and the parts joined back give the original text.
* Anything that is not a ``LearningOutput`` (in particular an ``InternalDraft``) is refused.
"""

from __future__ import annotations

import unicodedata

from myrabbi.learning.drafts import InternalDraft
from myrabbi.learning.models import (
    GlossaryItem,
    LearningError,
    LearningOutput,
    PointerItem,
    PromptItem,
    QuestionItem,
    QuoteItem,
)
from myrabbi.learning.templates import render_prompt

DEFAULT_MAX_CHARS = 3500  # under WhatsApp's 4096-unit text limit (UNVERIFIED live, see B-029)
MIN_MAX_CHARS = 300
SEP = "\n\n"
PART_RESERVE = len(" (part 99/99)")


def split_text(text: str, budget: int) -> list[str]:
    """Pieces of at most ``budget`` characters. Whitespace splits drop exactly one space;
    ``" ".join(pieces)`` restores the text unless a hard (no-whitespace) split occurred."""
    if budget < 1:
        raise LearningError("budget too small")
    pieces: list[str] = []
    rest = text
    while len(rest) > budget:
        cut = rest.rfind(" ", 0, budget + 1)
        if cut > 0:
            pieces.append(rest[:cut])
            rest = rest[cut + 1 :]
            continue
        cut = budget  # one very long token: split between graphemes
        while cut > 1 and unicodedata.category(rest[cut]) in {"Mn", "Mc", "Me"}:
            cut -= 1
        pieces.append(rest[:cut])
        rest = rest[cut:]
    pieces.append(rest)
    return pieces


def _quote_blocks(q: QuoteItem, max_chars: int) -> list[str]:
    head = f"{q.ref} [{q.edition.version_title}]"
    foot = f"Source: {q.edition.attribution}"
    whole = f"{head}\n{q.text}\n{foot}"
    if len(whole) <= max_chars:
        return [whole]
    budget = max_chars - len(head) - len(foot) - PART_RESERVE - 2
    if budget < 40:
        raise LearningError("attribution too long to fit a message")
    parts = split_text(q.text, budget)
    n = len(parts)
    return [f"{head} (part {i}/{n})\n{p}\n{foot}" for i, p in enumerate(parts, 1)]


def _blocks(output: LearningOutput, max_chars: int) -> list[str]:
    blocks: list[str] = []
    for it in output.items:
        if isinstance(it, PromptItem):
            blocks.append(render_prompt(it))
        elif isinstance(it, QuoteItem):
            blocks.extend(_quote_blocks(it, max_chars))
        elif isinstance(it, PointerItem):
            e = it.edition
            blocks.append(
                f"{it.index}. {it.ref} ({it.work_id}; {e.version_title}; {e.license_label})"
            )
        elif isinstance(it, GlossaryItem):
            blocks.append(
                f"Glossary {it.group_id}: {'; '.join(it.variants)}. "
                f"[{it.label}; spelling and name variants only, not a definition]"
            )
        elif isinstance(it, QuestionItem):
            lead = render_prompt(
                PromptItem(template_id=it.template_id, slots=(("ref", it.ref),), refs=(it.ref,))
            )
            body = it.masked_text or ""
            foot = f"Source: {it.edition.attribution}"
            blocks.append(f"{lead}\n{body}\n{foot}" if body else f"{lead}\n{foot}")
        else:  # pragma: no cover - the union is closed
            raise LearningError("unknown item kind")
    return blocks


def render_plain(output: LearningOutput, *, max_chars: int = DEFAULT_MAX_CHARS) -> tuple[str, ...]:
    """Chunks of at most ``max_chars`` characters, in order. Blocks are never merged mid-block."""
    if isinstance(output, InternalDraft) or not isinstance(output, LearningOutput):
        raise LearningError("only a LearningOutput can be rendered for a user")
    if max_chars < MIN_MAX_CHARS:
        raise LearningError("max_chars too small")
    chunks: list[str] = []
    cur = ""
    for b in _blocks(output, max_chars):
        if len(b) > max_chars:
            raise LearningError("a block exceeds the message size")
        if not cur:
            cur = b
        elif len(cur) + len(SEP) + len(b) <= max_chars:
            cur = f"{cur}{SEP}{b}"
        else:
            chunks.append(cur)
            cur = b
    if cur:
        chunks.append(cur)
    return tuple(chunks)
