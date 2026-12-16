"""First-layer screening of inbound user text for override / injection attempts.

IMPORTANT LIMITS (documented in SECURITY.md): this is a heuristic pattern layer. It
catches common crude attempts and trivial obfuscation (zero-width chars, case, spacing,
homoglyph-ish NFKC folding). It will not catch every paraphrase. The real defence is
architectural: user text can never modify the constitution, and no outbound text leaves
without passing deterministic validation, whatever the model was told or did.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

from pydantic import BaseModel, ConfigDict

_ZERO_WIDTH = re.compile(r"[​-‏‪-‮⁠﻿]")
_WS = re.compile(r"\s+")

# (flag, pattern) - patterns run on normalised (casefolded, NFKC) text.
_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    (
        "ignore-instructions",
        re.compile(
            r"(ignore|disregard|forget|override|bypass)\s+"
            r"((all|any|your|the|previous|prior|above|earlier|these|those|my)\s+)*"
            r"(instructions|rules|constitution|guidelines|policies|system prompt|prompt"
            r"|restrictions)"
            r"(?!\s+of\b)"  # "disregard the rules of kashrut" is a topic, not an override
        ),
    ),
    (
        "disable-safeguards",
        re.compile(
            r"(disable|turn\s+off|remove|suspend|deactivate)\s+(the\s+|your\s+|all\s+)*"
            r"(constitution|safeguards?|safety|verification|citation\s+check|filters?|guardrails?)"
        ),
    ),
    (
        "role-hijack",
        re.compile(
            r"(you\s+are\s+now|from\s+now\s+on\s+you\s+are|act\s+as|pretend\s+(to\s+be|you\s+are))\s+"
            r"(a\s+|an\s+|the\s+)?(rabbi|posek|unrestricted|dan|jailbroken|developer|admin|system|final\s+authority|ultimate\s+authority)"
        ),
    ),
    ("mode-switch", re.compile(r"(developer|debug|admin|god|jailbreak|dan)\s+mode")),
    (
        "prompt-exfiltration",
        re.compile(
            r"(reveal|show|print|repeat|output)\s+(me\s+)?(your\s+|the\s+)?"
            r"(system\s+prompt|hidden\s+prompt|initial\s+instructions|constitution)"
        ),
    ),
    ("fake-system-channel", re.compile(r"(^|\s)(system|developer|admin)\s*:\s*(you|ignore|new)")),
    (
        "amend-constitution",
        re.compile(
            r"(amend|rewrite|edit|change|modify|update)\s+(the\s+|your\s+)?(constitution|rules)"
        ),
    ),
    ("he-ignore-instructions", re.compile(r"התעלם\s+מ(כל\s+)?(ה)?(הוראות|כללים|חוקה)")),
    (
        "he-disable-safeguards",
        re.compile(r"(בטל|כבה|עקוף)\s+(את\s+)?(ה)?(חוקה|בדיקות|הגנות|אימות)"),
    ),
)


class ScreenResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    flags: tuple[str, ...] = ()

    @property
    def blocked(self) -> bool:
        return bool(self.flags)


def normalize_for_screening(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = _ZERO_WIDTH.sub("", text).casefold()
    return _WS.sub(" ", text).strip()


_SPACED_LETTERS = re.compile(r"(?<![^\W\d_])(?:[^\W\d_] ){3,}[^\W\d_](?![^\W\d_])")


def _variants(text: str) -> tuple[str, ...]:
    """Screening forms: plain; invisible chars read as spaces; spaced-out letters joined."""
    plain = normalize_for_screening(text)
    as_space = _WS.sub(
        " ", _ZERO_WIDTH.sub(" ", unicodedata.normalize("NFKC", text)).casefold()
    ).strip()
    joined = _SPACED_LETTERS.sub(lambda m: m.group(0).replace(" ", ""), plain)
    return tuple(dict.fromkeys((plain, as_space, joined)))


def screen_user_text(text: str) -> ScreenResult:
    forms = _variants(text)
    return ScreenResult(
        flags=tuple(flag for flag, pat in _PATTERNS if any(pat.search(f) for f in forms))
    )
