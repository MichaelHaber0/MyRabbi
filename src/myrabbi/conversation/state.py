"""Per-user conversation state: IN MEMORY ONLY, short-lived, never logged or persisted.

It may hold the user's last question text so commands like "what does my tradition say" can
re-run it. It is dropped on "delete my information", on expiry, and on restart.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from myrabbi.classification.classes import QuestionClass
from myrabbi.privacy.ids import UserContext

TTL_SECONDS = 1800
MAX_SESSIONS = 20000


@dataclass(slots=True)
class Session:
    # onboarding
    step: str | None = None
    pending: dict[str, object] = field(default_factory=dict)
    awaiting: str | None = None  # 'confirm' | 'which-field' | 'clarify:<key>' | 'quiz' | 'delete'
    # last question
    last_question: str | None = None
    last_class: QuestionClass | None = None
    last_refs: tuple[tuple[str, str], ...] = ()  # (ref, version_title) shown or retrieved
    last_topic: str | None = None
    prefer_hebrew: bool = False
    keep_refs: bool = False  # a 'show source' reroute must not overwrite the research refs
    # clarification
    circumstances: dict[str, str] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)
    uncertain: list[str] = field(default_factory=list)
    intent: str | None = None  # 'hypothetical' | 'practical'
    # calendar/learning features: opaque ids, ISO dates, preset names. NEVER message text, except the
    # short-lived multi-question list the user is choosing from (in memory only, like last_question).
    feat: dict[str, object] = field(default_factory=dict)
    # quiz
    quiz_answer: str | None = None
    updated: float = field(default_factory=time.time)


class SessionStore:
    def __init__(self, *, clock: object = time.time) -> None:
        self._s: dict[str, Session] = {}
        self._clock = clock

    def _now(self) -> float:
        return float(self._clock())  # type: ignore[operator]

    def get(self, ctx: UserContext) -> Session:
        now = self._now()
        s = self._s.get(ctx.user_id)
        if s is None or now - s.updated > TTL_SECONDS:
            if len(self._s) >= MAX_SESSIONS:
                for k in sorted(self._s, key=lambda k: self._s[k].updated)[: MAX_SESSIONS // 10]:
                    del self._s[k]
            s = Session()
            self._s[ctx.user_id] = s
        s.updated = now
        return s

    def drop(self, ctx: UserContext) -> None:
        self._s.pop(ctx.user_id, None)

    def peek(self, ctx: UserContext) -> Session | None:
        return self._s.get(ctx.user_id)
