"""Learning sessions: pure, deterministic state transitions over a ``SourcePort``.

``LearningEngine.step(state, command)`` returns a NEW ``SessionState`` and a ``LearningOutput``.
The state holds opaque ids, source references, edition titles and counters; it never holds user
message text (a reply typed during a quiz is compared and discarded). Any internal error or
refusal shows a fixed prompt and leaves the state unchanged: errors never produce partial text.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from myrabbi.learning import chavruta
from myrabbi.learning.drafts import DraftExplainer, InternalDraft, ReviewSink
from myrabbi.learning.gating import displayable, edition_label, license_allowed
from myrabbi.learning.glossary import Glossary, to_item
from myrabbi.learning.models import (
    EditionLabel,
    LearningError,
    LearningOutput,
    OutputItem,
    PointerItem,
    PromptItem,
    QuestionItem,
    QuestionKind,
    QuoteItem,
    Track,
)
from myrabbi.learning.port import CommentaryRef, EditionInfo, SourcePort
from myrabbi.learning.refs import EXAMPLES, ParsedRef, parse_ref
from myrabbi.learning.templates import prompt

MAX_VISITED = 200
MAX_POINTERS = 20
MAX_EDITIONS = 20
_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_PLAN_LABEL = re.compile(r"^[A-Za-z0-9 '_.-]{1,60}$")


class Command(StrEnum):
    NEXT = "next"
    PREVIOUS = "previous"
    NEXT_SECTION = "next-section"
    SECTION_START = "section-start"
    REPEAT = "repeat"
    COMMENTARY = "commentary"
    OPEN = "open"
    EDITIONS = "editions"
    EDITION = "edition"
    GOTO = "goto"
    TERMS = "terms"
    GLOSSARY = "glossary"
    QUIZ = "quiz"
    SHOW = "show"
    SKIP = "skip"
    STOP_QUIZ = "stop-quiz"
    ANSWER = "answer"
    PROGRESS = "progress"
    EXPLAIN = "explain"
    HELP = "help"


class ParsedCommand(BaseModel):
    """``arg`` is transient input (a term, a number, a reference, a quiz reply). It is consumed by
    the step and never stored."""

    model_config = ConfigDict(frozen=True)

    command: Command
    arg: str | None = None


_WORDS: dict[str, Command] = {
    "next": Command.NEXT,
    "n": Command.NEXT,
    "continue": Command.NEXT,
    "back": Command.PREVIOUS,
    "previous": Command.PREVIOUS,
    "prev": Command.PREVIOUS,
    "next section": Command.NEXT_SECTION,
    "next chapter": Command.NEXT_SECTION,
    "next page": Command.NEXT_SECTION,
    "next siman": Command.NEXT_SECTION,
    "section start": Command.SECTION_START,
    "repeat": Command.REPEAT,
    "again": Command.REPEAT,
    "commentary": Command.COMMENTARY,
    "commentaries": Command.COMMENTARY,
    "editions": Command.EDITIONS,
    "terms": Command.TERMS,
    "quiz": Command.QUIZ,
    "quiz me": Command.QUIZ,
    "progress": Command.PROGRESS,
    "explain": Command.EXPLAIN,
    "help": Command.HELP,
}
_QUIZ_WORDS: dict[str, Command] = {
    "show": Command.SHOW,
    "skip": Command.SKIP,
    "stop quiz": Command.STOP_QUIZ,
    "quit quiz": Command.STOP_QUIZ,
}
_OPEN = re.compile(r"^open (\d{1,2})$")
_EDITION = re.compile(r"^edition (\d{1,2})$")
_GOTO = re.compile(r"^(?:go ?to) +(.+)$", re.I)
_GLOSS = re.compile(r"^(?:glossary|term) +(.+)$", re.I)
MAX_INPUT = 200


def parse_command(text: str, *, in_quiz: bool = False) -> ParsedCommand:
    """Closed keyword table. During a quiz the only commands are show / skip / stop quiz and
    anything else is the learner's ANSWER. Unknown input outside a quiz is HELP (not stored)."""
    raw = " ".join(text.split())[:MAX_INPUT]
    key = raw.casefold().rstrip(".!?")
    if in_quiz:
        cmd = _QUIZ_WORDS.get(key)
        return ParsedCommand(command=cmd) if cmd else ParsedCommand(command=Command.ANSWER, arg=raw)
    if key in _WORDS:
        return ParsedCommand(command=_WORDS[key])
    if m := _OPEN.match(key):
        return ParsedCommand(command=Command.OPEN, arg=m[1])
    if m := _EDITION.match(key):
        return ParsedCommand(command=Command.EDITION, arg=m[1])
    if m := _GOTO.match(raw):
        return ParsedCommand(command=Command.GOTO, arg=m[1].strip())
    if m := _GLOSS.match(raw):
        return ParsedCommand(command=Command.GLOSSARY, arg=m[1].strip())
    return ParsedCommand(command=Command.HELP)


class ReadingPlan(BaseModel):
    """A reading range supplied by the caller (e.g. a weekly parasha from a calendar or reviewed
    data source). This package ships NO parasha table: boundaries are not guessed."""

    model_config = ConfigDict(frozen=True)

    label: str
    start_ref: str
    end_ref: str

    @field_validator("label")
    @classmethod
    def _label_ok(cls, v: str) -> str:
        if not _PLAN_LABEL.fullmatch(v):
            raise ValueError("plan label must be a short plain label")
        return v


class QuizPhase(StrEnum):
    ASKED = "asked"
    REVEALED = "revealed"


class QuizState(BaseModel):
    model_config = ConfigDict(frozen=True)

    cursor_ref: str
    kind: QuestionKind
    phase: QuizPhase
    blank_index: int | None = None
    rotation: int = Field(default=0, ge=0)
    asked: int = Field(default=0, ge=0)
    graded: int = Field(default=0, ge=0)
    matched: int = Field(default=0, ge=0)


class SessionState(BaseModel):
    """Progress only. No message text, no user identity beyond the caller's opaque id."""

    model_config = ConfigDict(frozen=True)

    session_id: str
    track: Track
    position: str
    edition: str | None = None
    plan: ReadingPlan | None = None
    visited: tuple[str, ...] = ()
    segments_read: int = Field(default=0, ge=0)
    commentary: tuple[CommentaryRef, ...] = ()
    editions_offered: tuple[str, ...] = ()
    quiz: QuizState | None = None

    @field_validator("session_id")
    @classmethod
    def _opaque_id(cls, v: str) -> str:
        if not _ID.fullmatch(v) or v.isdigit():
            raise ValueError("session id must be an opaque token (not a phone-like number)")
        return v


class StepResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    state: SessionState
    output: LearningOutput


class InMemorySessionStore:
    def __init__(self) -> None:
        self._by_id: dict[str, SessionState] = {}

    def get(self, session_id: str) -> SessionState | None:
        return self._by_id.get(session_id)

    def put(self, state: SessionState) -> None:
        self._by_id[state.session_id] = state

    def erase(self, session_id: str) -> bool:
        return self._by_id.pop(session_id, None) is not None


class LearningConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    preferred_editions: tuple[str, ...] = ()  # tried in order when the user has not chosen one
    works: frozenset[str] | None = None  # optionally restrict the works/tractates/codes


class LearningEngine:
    def __init__(
        self,
        port: SourcePort,
        *,
        glossary: Glossary | None = None,
        config: LearningConfig | None = None,
        explainer: DraftExplainer | None = None,
        review_sink: ReviewSink | None = None,
    ) -> None:
        self._port = port
        self._glossary = glossary
        self._cfg = config or LearningConfig()
        self._explainer = explainer
        self._sink = review_sink

    # ---- public API ---------------------------------------------------------------------------

    def start(
        self,
        session_id: str,
        track: Track,
        ref: str,
        *,
        edition: str | None = None,
        plan: ReadingPlan | None = None,
    ) -> StepResult:
        """Open a session at ``ref`` (must be a valid ref for the track) and show it."""
        start_ref = plan.start_ref if plan is not None else ref
        parsed = parse_ref(track, start_ref, works=self._cfg.works)
        if parsed is None:
            raise LearningError(f"not a valid {track.value} reference")
        if plan is not None and parse_ref(track, plan.end_ref, works=self._cfg.works) is None:
            raise LearningError("reading plan end is not a valid reference for the track")
        state = SessionState(
            session_id=session_id,
            track=track,
            position=parsed.canonical(),
            edition=edition,
            plan=plan,
        )
        return self._guard(state, lambda: self._start(state, parsed))

    def step(self, state: SessionState, cmd: ParsedCommand) -> StepResult:
        return self._guard(state, lambda: self._step(state, cmd))

    # ---- internals ----------------------------------------------------------------------------

    def _guard(self, state: SessionState, fn: Callable[[], StepResult]) -> StepResult:
        try:
            return fn()
        except Exception:  # fail closed: a fixed prompt, the old state, no partial output
            return StepResult(state=state, output=_out(prompt("nav.error")))

    def _start(self, state: SessionState, parsed: ParsedRef) -> StepResult:
        items: list[OutputItem] = []
        if state.track is Track.HALACHA:
            items.append(prompt("halacha.notice"))
        if state.track is Track.GEMARA:
            items.append(prompt("gemara.structure_note"))
        res = self._show(state, parsed.canonical(), count=True)
        return StepResult(state=res.state, output=_out(*items, *res.output.items))

    def _step(self, state: SessionState, cmd: ParsedCommand) -> StepResult:
        c = cmd.command
        if state.quiz is not None:
            if c in (Command.SHOW, Command.SKIP, Command.STOP_QUIZ, Command.ANSWER):
                return self._quiz_step(state, cmd)
            if c is Command.PROGRESS:
                return self._progress(state)
            return StepResult(state=state, output=_out(prompt("nav.quiz_active")))
        if c in (Command.SHOW, Command.SKIP, Command.STOP_QUIZ, Command.ANSWER):
            return StepResult(state=state, output=_out(prompt("nav.unknown_command")))
        handlers: dict[Command, Callable[[], StepResult]] = {
            Command.NEXT: lambda: self._move(state, forward=True),
            Command.PREVIOUS: lambda: self._move(state, forward=False),
            Command.NEXT_SECTION: lambda: self._section(state, next_section=True),
            Command.SECTION_START: lambda: self._section(state, next_section=False),
            Command.REPEAT: lambda: self._show(state, state.position, count=False),
            Command.COMMENTARY: lambda: self._commentary(state),
            Command.OPEN: lambda: self._open(state, cmd.arg),
            Command.EDITIONS: lambda: self._editions(state),
            Command.EDITION: lambda: self._choose_edition(state, cmd.arg),
            Command.GOTO: lambda: self._goto(state, cmd.arg),
            Command.TERMS: lambda: self._terms(state),
            Command.GLOSSARY: lambda: self._glossary_lookup(state, cmd.arg),
            Command.QUIZ: lambda: self._quiz_start(state),
            Command.PROGRESS: lambda: self._progress(state),
            Command.EXPLAIN: lambda: self._explain(state),
            Command.HELP: lambda: StepResult(
                state=state, output=_out(prompt("nav.unknown_command"))
            ),
        }
        return handlers[c]()

    # -- editions ---------------------------------------------------------------------------

    def _permitted(self, ref: str) -> tuple[EditionInfo, ...]:
        eds = self._port.editions(ref)
        return tuple(e for e in eds if license_allowed(self._port.policy, e.license))[:MAX_EDITIONS]

    def _edition_for(self, state: SessionState, ref: str) -> str | None:
        """The edition to read ``ref`` in: the learner's choice if it exists there, otherwise (only
        when nothing was chosen) the first preferred permitted edition, else the first by title."""
        permitted = [e.version_title for e in self._permitted(ref)]
        if state.edition is not None:
            return state.edition if state.edition in permitted else None
        for t in self._cfg.preferred_editions:
            if t in permitted:
                return t
        return sorted(permitted)[0] if permitted else None

    def _neighbour(
        self, state: SessionState, ref: str, edition: str | None, *, forward: bool = True
    ) -> str | None:
        """The adjacent ref in the stored order, only if it is a valid ref of the same track and
        the same work (a port bug can never walk the learner into a different text)."""
        if edition is None:
            return None
        nb = self._port.neighbours(ref, edition)
        target = nb.next if forward else nb.previous
        here = parse_ref(state.track, ref, works=self._cfg.works)
        there = parse_ref(state.track, target, works=self._cfg.works) if target else None
        if here is None or there is None or there.work != here.work:
            return None
        return there.canonical() if there.canonical() == target else None

    # -- showing text -------------------------------------------------------------------------

    def _show(self, state: SessionState, ref: str, *, count: bool) -> StepResult:
        edition = self._edition_for(state, ref)
        if edition is None:
            if state.edition is not None and self._permitted(ref):
                return StepResult(
                    state=state,
                    output=_out(prompt("nav.edition_missing", edition=state.edition, ref=ref)),
                )
            return StepResult(state=state, output=_out(prompt("nav.not_found", ref=ref)))
        d = displayable(self._port, ref, edition)
        if d.quote is None:
            reason = d.failure or "unknown"
            return StepResult(
                state=state, output=_out(prompt("nav.not_displayable", ref=ref, reason=reason))
            )
        prev_ref = self._neighbour(state, ref, edition, forward=False)
        next_ref = self._neighbour(state, ref, edition)
        new = state.model_copy(
            update={
                "edition": edition,  # pin the default so the edition never changes silently
                "position": ref,
                "visited": _visit(state.visited, ref) if count else state.visited,
                "segments_read": state.segments_read + (1 if count else 0),
                "commentary": (),
            }
        )
        out = _out(
            d.quote,
            prompt(
                "nav.position",
                refs=(ref,),
                label=d.quote.edition,
                ref=ref,
                previous=prev_ref or "none",
                next=next_ref or "none",
            ),
        )
        return StepResult(state=new, output=out)

    def _move(self, state: SessionState, *, forward: bool) -> StepResult:
        pos = state.position
        if forward and state.plan is not None and pos == state.plan.end_ref:
            return StepResult(
                state=state,
                output=_out(prompt("nav.plan_complete", plan=state.plan.label, ref=pos)),
            )
        edition = self._edition_for(state, pos)
        if edition is None:
            return StepResult(state=state, output=_out(prompt("nav.not_found", ref=pos)))
        target = self._neighbour(state, pos, edition, forward=forward)
        if target is None:
            return StepResult(
                state=state,
                output=_out(prompt("nav.end_of_text" if forward else "nav.start_of_text", ref=pos)),
            )
        return self._show(state, target, count=True)

    def _section(self, state: SessionState, *, next_section: bool) -> StepResult:
        parsed = parse_ref(state.track, state.position, works=self._cfg.works)
        if parsed is None:
            raise LearningError("position is not a valid reference")
        target = parsed.next_section_start() if next_section else parsed.section_start()
        return self._show(state, target, count=True)

    def _goto(self, state: SessionState, arg: str | None) -> StepResult:
        parsed = parse_ref(state.track, arg or "", works=self._cfg.works)
        if parsed is None:
            return StepResult(
                state=state,
                output=_out(prompt("nav.goto_invalid", example=EXAMPLES[state.track])),
            )
        return self._show(state, parsed.canonical(), count=True)

    # -- editions & commentary ----------------------------------------------------------------

    def _editions(self, state: SessionState) -> StepResult:
        eds = self._permitted(state.position)
        if not eds:
            return StepResult(
                state=state, output=_out(prompt("nav.editions_none", ref=state.position))
            )
        items: list[OutputItem] = [prompt("nav.editions_header", ref=state.position)]
        for i, e in enumerate(eds, 1):
            items.append(
                prompt(
                    "nav.edition_line",
                    refs=(state.position,),
                    index=i,
                    edition=e.version_title,
                    language=e.language,
                    license=e.license,
                )
            )
        new = state.model_copy(update={"editions_offered": tuple(e.version_title for e in eds)})
        return StepResult(state=new, output=_out(*items))

    def _choose_edition(self, state: SessionState, arg: str | None) -> StepResult:
        n = int(arg) if arg and arg.isdigit() else 0
        if not 1 <= n <= len(state.editions_offered):
            return StepResult(state=state, output=_out(prompt("nav.edition_invalid")))
        title = state.editions_offered[n - 1]
        new = state.model_copy(update={"edition": title, "editions_offered": ()})
        return StepResult(state=new, output=_out(prompt("nav.edition_chosen", edition=title)))

    def _commentary(self, state: SessionState) -> StepResult:
        usable: list[CommentaryRef] = []
        labels: list[EditionLabel] = []
        for c in self._port.commentary_refs(state.position):
            if not license_allowed(self._port.policy, c.license):
                continue
            seg = self._port.fetch(c.ref, c.version_title)
            if seg is None:
                continue
            lab = edition_label(seg)
            if lab is None:
                continue
            usable.append(c)
            labels.append(lab)
            if len(usable) >= MAX_POINTERS:
                break
        if not usable:
            return StepResult(
                state=state.model_copy(update={"commentary": ()}),
                output=_out(prompt("nav.commentary_none", ref=state.position)),
            )
        items: list[OutputItem] = [prompt("nav.commentary_header", ref=state.position)]
        for i, (c, lab) in enumerate(zip(usable, labels, strict=True), 1):
            items.append(PointerItem(index=i, ref=c.ref, work_id=c.work_id, edition=lab))
        return StepResult(
            state=state.model_copy(update={"commentary": tuple(usable)}), output=_out(*items)
        )

    def _open(self, state: SessionState, arg: str | None) -> StepResult:
        n = int(arg) if arg and arg.isdigit() else 0
        if not 1 <= n <= len(state.commentary):
            return StepResult(state=state, output=_out(prompt("nav.open_invalid")))
        c = state.commentary[n - 1]
        d = displayable(self._port, c.ref, c.version_title)
        if d.quote is None:
            return StepResult(
                state=state,
                output=_out(
                    prompt("nav.not_displayable", ref=c.ref, reason=d.failure or "unknown")
                ),
            )
        return StepResult(state=state, output=_out(d.quote))

    # -- glossary, progress, explanation ------------------------------------------------------

    def _terms(self, state: SessionState) -> StepResult:
        edition = self._edition_for(state, state.position)
        d = displayable(self._port, state.position, edition) if edition else None
        if self._glossary is None or d is None or d.quote is None:
            return StepResult(
                state=state, output=_out(prompt("glossary.terms_none", ref=state.position))
            )
        groups = self._glossary.terms_in(d.quote.text)
        if not groups:
            return StepResult(
                state=state, output=_out(prompt("glossary.terms_none", ref=state.position))
            )
        return StepResult(
            state=state, output=_out(*(to_item(g, refs=(state.position,)) for g in groups))
        )

    def _glossary_lookup(self, state: SessionState, term: str | None) -> StepResult:
        groups = self._glossary.lookup(term or "") if self._glossary is not None else ()
        if not groups:
            return StepResult(state=state, output=_out(prompt("glossary.none")))
        return StepResult(state=state, output=_out(*(to_item(g) for g in groups)))

    def _progress(self, state: SessionState) -> StepResult:
        last = state.visited[-1] if state.visited else state.position
        return StepResult(
            state=state,
            output=_out(prompt("nav.progress", refs=(last,), read=state.segments_read, ref=last)),
        )

    def _explain(self, state: SessionState) -> StepResult:
        if self._explainer is None or self._sink is None:
            return StepResult(state=state, output=_out(prompt("explain.unavailable")))
        edition = self._edition_for(state, state.position)
        d = displayable(self._port, state.position, edition) if edition else None
        if d is None or d.quote is None:
            return StepResult(state=state, output=_out(prompt("explain.unavailable")))
        draft = self._explainer.draft(state.position, d.quote.text)
        if draft is None:
            return StepResult(state=state, output=_out(prompt("explain.unavailable")))
        if not isinstance(draft, InternalDraft):
            raise LearningError("explainer must return an InternalDraft")
        self._sink.submit(draft)  # the review pathway is the only destination
        return StepResult(state=state, output=_out(prompt("explain.queued")))

    # -- chavruta ----------------------------------------------------------------------------

    def _quiz_start(self, state: SessionState) -> StepResult:
        intro = prompt("chavruta.intro")
        res = self._ask(state, state.position, rotation=0, asked=0, graded=0, matched=0)
        return StepResult(state=res.state, output=_out(intro, *res.output.items))

    def _ask(
        self,
        state: SessionState,
        ref: str,
        *,
        rotation: int,
        asked: int,
        graded: int,
        matched: int,
    ) -> StepResult:
        """Ask the next question at ``ref`` (trying the following segments if ``ref`` cannot be
        shown). Ends the quiz with a summary if no question can be formed."""
        cursor: str | None = ref
        for _ in range(3):
            if cursor is None:
                break
            edition = self._edition_for(state, cursor)
            d = displayable(self._port, cursor, edition) if edition else None
            if d is not None and d.quote is not None:
                q = self._question(state, d.quote, rotation)
                if q is not None:
                    kind, blank, item = q
                    quiz = QuizState(
                        cursor_ref=cursor,
                        kind=kind,
                        phase=QuizPhase.ASKED,
                        blank_index=blank,
                        rotation=rotation + 1,
                        asked=asked + 1,
                        graded=graded,
                        matched=matched,
                    )
                    return StepResult(
                        state=state.model_copy(update={"quiz": quiz}), output=_out(*item)
                    )
            cursor = self._neighbour(state, cursor, edition)
        return self._finish_quiz(
            state, asked=asked, graded=graded, matched=matched, unavailable=True
        )

    def _question(
        self, state: SessionState, quote: QuoteItem, rotation: int
    ) -> tuple[QuestionKind, int | None, tuple[OutputItem, ...]] | None:
        order = chavruta.ROTATION
        for offset in range(len(order)):
            kind = order[(rotation + offset) % len(order)]
            ref, ed = quote.ref, quote.edition
            if kind is QuestionKind.SAY:
                return kind, None, (prompt("question.say", refs=(ref,), label=ed, ref=ref),)
            if kind is QuestionKind.CLOZE:
                idx = chavruta.choose_blank(ref, ed.version_title, quote.text)
                if idx is None:
                    continue
                q = QuestionItem(
                    question_kind=kind,
                    template_id="question.cloze",
                    ref=ref,
                    edition=ed,
                    masked_text=chavruta.mask(quote.text, idx),
                )
                return kind, idx, (q,)
            nxt = self._neighbour(state, ref, ed.version_title)
            if nxt is None:
                continue
            if displayable(self._port, nxt, ed.version_title).quote is None:
                continue
            return kind, None, (prompt("question.next", refs=(ref,), label=ed, ref=ref),)
        return None

    def _quiz_step(self, state: SessionState, cmd: ParsedCommand) -> StepResult:
        quiz = state.quiz
        if quiz is None:
            raise LearningError("no quiz running")
        c = cmd.command
        if c is Command.STOP_QUIZ:
            return self._finish_quiz(
                state, asked=quiz.asked, graded=quiz.graded, matched=quiz.matched
            )
        if quiz.phase is QuizPhase.REVEALED or c is Command.SKIP:
            if c is Command.ANSWER:
                return StepResult(state=state, output=_out(prompt("quiz.next_prompt")))
            edition = self._edition_for(state, quiz.cursor_ref)
            nxt = self._neighbour(state, quiz.cursor_ref, edition)
            if nxt is None:
                return self._finish_quiz(
                    state, asked=quiz.asked, graded=quiz.graded, matched=quiz.matched
                )
            return self._ask(
                state,
                nxt,
                rotation=quiz.rotation,
                asked=quiz.asked,
                graded=quiz.graded,
                matched=quiz.matched,
            )
        edition = self._edition_for(state, quiz.cursor_ref)
        d = displayable(self._port, quiz.cursor_ref, edition) if edition else None
        if d is None or d.quote is None:
            return self._finish_quiz(
                state, asked=quiz.asked, graded=quiz.graded, matched=quiz.matched, unavailable=True
            )
        quote = d.quote
        revealed = quiz.model_copy(update={"phase": QuizPhase.REVEALED})
        nxt_prompt = prompt("quiz.next_prompt")
        if quiz.kind is QuestionKind.SAY:
            items: list[OutputItem] = [
                prompt(
                    "question.say.reveal", refs=(quote.ref,), label=quote.edition, ref=quote.ref
                ),
                quote,
                nxt_prompt,
            ]
        elif quiz.kind is QuestionKind.NEXT_SEGMENT:
            nxt = self._neighbour(state, quote.ref, quote.edition.version_title)
            nd = displayable(self._port, nxt, quote.edition.version_title) if nxt else None
            if nd is None or nd.quote is None or nxt is None:
                return self._finish_quiz(
                    state,
                    asked=quiz.asked,
                    graded=quiz.graded,
                    matched=quiz.matched,
                    unavailable=True,
                )
            items = [
                prompt(
                    "question.next.reveal",
                    refs=(quote.ref, nxt),
                    label=quote.edition,
                    ref=quote.ref,
                    next=nxt,
                ),
                nd.quote,
                nxt_prompt,
            ]
        else:  # CLOZE
            if quiz.blank_index is None:
                raise LearningError("cloze question without a blank")
            if c is Command.ANSWER:
                ok = chavruta.grade(quote.text, quiz.blank_index, cmd.arg or "")
                revealed = revealed.model_copy(
                    update={"graded": quiz.graded + 1, "matched": quiz.matched + (1 if ok else 0)}
                )
                items = (
                    [prompt("question.cloze.match", refs=(quote.ref,), label=quote.edition)]
                    if ok
                    else [
                        prompt("question.cloze.nomatch", refs=(quote.ref,), label=quote.edition),
                        quote,
                    ]
                )
            else:  # SHOW
                items = [
                    prompt("question.cloze.nomatch", refs=(quote.ref,), label=quote.edition),
                    quote,
                ]
            items.append(nxt_prompt)
        return StepResult(state=state.model_copy(update={"quiz": revealed}), output=_out(*items))

    def _finish_quiz(
        self,
        state: SessionState,
        *,
        asked: int,
        graded: int,
        matched: int,
        unavailable: bool = False,
    ) -> StepResult:
        items: list[OutputItem] = []
        if unavailable:
            items.append(prompt("quiz.unavailable"))
        items.append(prompt("quiz.summary", asked=asked, matched=matched, graded=graded))
        return StepResult(state=state.model_copy(update={"quiz": None}), output=_out(*items))


def _visit(visited: tuple[str, ...], ref: str) -> tuple[str, ...]:
    if visited and visited[-1] == ref:
        return visited
    return (*visited, ref)[-MAX_VISITED:]


def _out(*items: OutputItem | PromptItem) -> LearningOutput:
    return LearningOutput(items=tuple(items))
