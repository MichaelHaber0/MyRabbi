"""Learning sessions end to end over an in-memory ``SourcePort``. SYNTHETIC fixtures only."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from myrabbi.learning import (
    Command,
    CommentaryRef,
    Glossary,
    GlossaryGroup,
    InMemoryReviewQueue,
    InMemorySessionStore,
    InternalDraft,
    LearningConfig,
    LearningEngine,
    LearningError,
    ParsedCommand,
    PromptItem,
    QuoteItem,
    ReadingPlan,
    SessionState,
    Track,
    parse_command,
    render_plain,
)
from myrabbi.learning.models import DISPLAY_CLASSES, GlossaryItem
from myrabbi.learning.templates import render_prompt
from myrabbi.sources.license import classify_license
from tests.learning_helpers import (
    CHUMASH_ROWS,
    ED_A,
    ED_B,
    FakePort,
    full_port,
)

SID = "session-abc12345"


def cmd(text: str, *, in_quiz: bool = False) -> ParsedCommand:
    return parse_command(text, in_quiz=in_quiz)


def texts(result_output: object) -> str:
    return "\n".join(render_plain(result_output))  # type: ignore[arg-type]


def prompts(out: object) -> list[str]:
    return [render_prompt(i) for i in out.items if isinstance(i, PromptItem)]  # type: ignore[attr-defined]


@pytest.fixture
def engine() -> LearningEngine:
    return LearningEngine(full_port())


# ---- command parsing --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "command"),
    [
        ("next", Command.NEXT),
        ("  NEXT. ", Command.NEXT),
        ("back", Command.PREVIOUS),
        ("Quiz me", Command.QUIZ),
        ("commentary", Command.COMMENTARY),
        ("next chapter", Command.NEXT_SECTION),
        ("editions", Command.EDITIONS),
        ("progress", Command.PROGRESS),
        ("something else entirely", Command.HELP),
    ],
)
def test_keyword_table(text: str, command: Command) -> None:
    assert cmd(text).command is command


def test_arguments_are_parsed_but_only_from_closed_shapes() -> None:
    assert cmd("open 3") == ParsedCommand(command=Command.OPEN, arg="3")
    assert cmd("edition 2") == ParsedCommand(command=Command.EDITION, arg="2")
    assert cmd("go to Genesis 2:1") == ParsedCommand(command=Command.GOTO, arg="Genesis 2:1")
    assert cmd("glossary Shabbos").arg == "Shabbos"
    assert cmd("open 123").command is Command.HELP


def test_in_quiz_everything_but_three_words_is_an_answer() -> None:
    assert cmd("show", in_quiz=True).command is Command.SHOW
    assert cmd("skip", in_quiz=True).command is Command.SKIP
    assert cmd("stop quiz", in_quiz=True).command is Command.STOP_QUIZ
    a = cmd("next", in_quiz=True)  # "next" may be the hidden word, so it is an answer
    assert a.command is Command.ANSWER and a.arg == "next"


def test_overlong_input_is_truncated_not_stored_whole() -> None:
    assert len(cmd("x" * 5000, in_quiz=True).arg or "") <= 200


# ---- start and navigation ---------------------------------------------------------------------


def test_start_shows_verbatim_text_with_attribution_and_position(engine: LearningEngine) -> None:
    r = engine.start(SID, Track.CHUMASH, "Genesis 1:1")
    q = r.output.quotes()[0]
    assert q.text == "synthetic alpha beta gamma delta" and q.ref == "Genesis 1:1"
    assert q.edition.version_title == ED_A and q.edition.license_label == "Public Domain"
    assert "Next: Genesis 1:2" in texts(r.output)
    assert r.state.position == "Genesis 1:1" and r.state.segments_read == 1


def test_start_with_invalid_ref_or_track_mismatch_raises(engine: LearningEngine) -> None:
    with pytest.raises(LearningError):
        engine.start(SID, Track.CHUMASH, "Berakhot 2a:1")
    with pytest.raises(LearningError):
        engine.start(SID, Track.GEMARA, "Genesis 1:1")


def test_next_and_back_follow_the_stored_order_across_chapters(engine: LearningEngine) -> None:
    s = engine.start(SID, Track.CHUMASH, "Genesis 1:3").state
    r = engine.step(s, cmd("next"))
    assert r.state.position == "Genesis 2:1" and r.output.quotes()[0].ref == "Genesis 2:1"
    r2 = engine.step(r.state, cmd("back"))
    assert r2.state.position == "Genesis 1:3"


def test_end_and_start_of_text_are_fixed_prompts_and_state_is_kept(engine: LearningEngine) -> None:
    last = engine.start(SID, Track.CHUMASH, "Genesis 2:2").state
    r = engine.step(last, cmd("next"))
    assert r.state == last and "no further segment" in prompts(r.output)[0]
    first = engine.start(SID, Track.CHUMASH, "Genesis 1:1").state
    r2 = engine.step(first, cmd("back"))
    assert r2.state == first and "no earlier segment" in prompts(r2.output)[0]


def test_goto_valid_and_invalid(engine: LearningEngine) -> None:
    s = engine.start(SID, Track.CHUMASH, "Genesis 1:1").state
    ok = engine.step(s, cmd("goto Genesis 2:2"))
    assert ok.state.position == "Genesis 2:2"
    bad = engine.step(s, cmd("goto Berakhot 2a:1"))
    assert bad.state == s and "Example: Genesis 1:1" in prompts(bad.output)[0]
    junk = engine.step(s, cmd("goto <script>"))
    assert junk.state == s


def test_missing_text_is_reported_and_state_unchanged(engine: LearningEngine) -> None:
    s = engine.start(SID, Track.CHUMASH, "Genesis 1:1").state
    r = engine.step(s, cmd("goto Genesis 40:1"))
    assert r.state == s and "no text at Genesis 40:1" in prompts(r.output)[0]


def test_repeat_does_not_count_as_progress(engine: LearningEngine) -> None:
    s = engine.start(SID, Track.CHUMASH, "Genesis 1:1").state
    r = engine.step(s, cmd("repeat"))
    assert r.state.segments_read == 1 and r.output.quotes()[0].ref == "Genesis 1:1"


def test_progress_counts_segments_and_last_ref(engine: LearningEngine) -> None:
    s = engine.start(SID, Track.CHUMASH, "Genesis 1:1").state
    s = engine.step(s, cmd("next")).state
    s = engine.step(s, cmd("next")).state
    p = prompts(engine.step(s, cmd("progress")).output)[0]
    assert "Segments read: 3" in p and "Genesis 1:3" in p


# ---- tracks -----------------------------------------------------------------------------------


def test_mishnah_shows_context_pointers(engine: LearningEngine) -> None:
    r = engine.start(SID, Track.MISHNAH, "Mishnah Berakhot 1:1")
    t = texts(r.output)
    assert "Previous: none. Next: Mishnah Berakhot 1:2." in t
    nxt = engine.step(r.state, cmd("next chapter"))
    assert nxt.state.position == "Mishnah Berakhot 2:1"


def test_gemara_is_structure_only_and_steps_by_amud(engine: LearningEngine) -> None:
    r = engine.start(SID, Track.GEMARA, "Berakhot 2a")
    assert "does not mark sugya boundaries" in texts(r.output)
    assert r.state.position == "Berakhot 2a:1"
    a = engine.step(r.state, cmd("next section"))
    assert a.state.position == "Berakhot 2b:1"
    d = engine.step(a.state, cmd("next page"))
    assert d.state.position == "Berakhot 3a:1"
    again = engine.step(d.state, cmd("next page"))
    assert again.state == d.state  # 3b does not exist: nothing shown, nothing invented


def test_halacha_start_carries_the_not_a_ruling_notice(engine: LearningEngine) -> None:
    r = engine.start(SID, Track.HALACHA, "Synthetic Code, Part One 1:1")
    t = texts(r.output)
    assert "not a halachic ruling" in t and "text navigation only" in t
    n = engine.step(r.state, cmd("next siman"))
    assert n.state.position == "Synthetic Code, Part One 2:1"


def test_section_start_returns_to_first_segment(engine: LearningEngine) -> None:
    s = engine.start(SID, Track.CHUMASH, "Genesis 1:3").state
    assert engine.step(s, cmd("section start")).state.position == "Genesis 1:1"


def test_reading_plan_stops_at_its_end(engine: LearningEngine) -> None:
    plan = ReadingPlan(label="Synthetic Plan", start_ref="Genesis 1:1", end_ref="Genesis 1:2")
    s = engine.start(SID, Track.CHUMASH, "ignored", plan=plan).state
    assert s.position == "Genesis 1:1"
    s = engine.step(s, cmd("next")).state
    r = engine.step(s, cmd("next"))
    assert r.state == s and "end of the reading Synthetic Plan" in prompts(r.output)[0]


def test_reading_plan_validates_its_endpoints_and_label() -> None:
    with pytest.raises(ValidationError):
        ReadingPlan(label="<bad>", start_ref="Genesis 1:1", end_ref="Genesis 1:2")
    eng = LearningEngine(full_port())
    with pytest.raises(LearningError):
        eng.start(
            SID,
            Track.CHUMASH,
            "x",
            plan=ReadingPlan(label="p", start_ref="Genesis 1:1", end_ref="nonsense"),
        )


def test_config_can_restrict_works() -> None:
    eng = LearningEngine(full_port(), config=LearningConfig(works=frozenset({"Exodus"})))
    with pytest.raises(LearningError):
        eng.start(SID, Track.CHUMASH, "Genesis 1:1")


# ---- editions ---------------------------------------------------------------------------------


def _two_editions() -> FakePort:
    p = FakePort()
    p.add(CHUMASH_ROWS, version_title=ED_A)
    p.add(CHUMASH_ROWS[:2], version_title=ED_B, license="CC-BY")
    return p


def test_users_chosen_edition_is_honoured_and_never_silently_replaced() -> None:
    eng = LearningEngine(_two_editions())
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1", edition=ED_B).state
    assert s.edition == ED_B
    r = eng.step(s, cmd("goto Genesis 1:3"))  # B has no 1:3; A does, but A was not chosen
    assert r.state == s and "has no text at" in prompts(r.output)[0]
    assert not r.output.quotes()


def test_the_default_edition_is_pinned_so_it_cannot_change_silently() -> None:
    eng = LearningEngine(_two_editions())
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    assert s.edition == ED_A


def test_default_edition_is_preferred_then_alphabetical() -> None:
    eng = LearningEngine(_two_editions())
    assert (
        eng.start(SID, Track.CHUMASH, "Genesis 1:1").output.quotes()[0].edition.version_title
        == ED_A
    )
    eng2 = LearningEngine(_two_editions(), config=LearningConfig(preferred_editions=(ED_B,)))
    assert (
        eng2.start(SID, Track.CHUMASH, "Genesis 1:1").output.quotes()[0].edition.version_title
        == ED_B
    )


def test_editions_list_and_choose_by_number() -> None:
    eng = LearningEngine(_two_editions())
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    listed = eng.step(s, cmd("editions"))
    assert listed.state.editions_offered == (ED_A, ED_B)
    chosen = eng.step(listed.state, cmd("edition 2"))
    assert chosen.state.edition == ED_B and chosen.state.editions_offered == ()
    bad = eng.step(chosen.state, cmd("edition 1"))
    assert "not one of the numbered editions" in prompts(bad.output)[0]


def test_editions_with_blocked_licences_are_never_offered_or_shown() -> None:
    p = FakePort()
    p.add(CHUMASH_ROWS, version_title="Share Alike Ed", license="CC-BY-SA")
    p.add(CHUMASH_ROWS, version_title="NC Ed", license="CC-BY-NC")
    p.add(CHUMASH_ROWS, version_title="Hold Ed", license="RIGHTS-HOLD: x")
    p.add(CHUMASH_ROWS, version_title=ED_A)
    eng = LearningEngine(p)
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    assert eng.step(s, cmd("editions")).state.editions_offered == (ED_A,)
    only_blocked = FakePort()
    only_blocked.add(CHUMASH_ROWS, license="CC-BY-SA")
    r = LearningEngine(only_blocked).start(SID, Track.CHUMASH, "Genesis 1:1")
    assert not r.output.quotes() and "no text at" in prompts(r.output)[0]


# ---- commentary pointers ----------------------------------------------------------------------


def _with_commentary() -> FakePort:
    p = full_port()
    p.add(
        [("Synth Commentary on Genesis 1:1", "synthetic gloss words here")],
        version_title="Synthetic Commentary Ed",
        work="Synth Commentary",
    )
    p.add(
        [("Blocked Commentary on Genesis 1:1", "blocked gloss words here")],
        version_title="Blocked Ed",
        license="CC-BY-SA",
        work="Blocked Commentary",
    )
    p.add_commentary(
        "Genesis 1:1",
        CommentaryRef(
            ref="Synth Commentary on Genesis 1:1",
            work_id="Synth Commentary",
            version_title="Synthetic Commentary Ed",
            license="Public Domain",
        ),
    )
    p.add_commentary(
        "Genesis 1:1",
        CommentaryRef(
            ref="Blocked Commentary on Genesis 1:1",
            work_id="Blocked Commentary",
            version_title="Blocked Ed",
            license="CC-BY-SA",
        ),
    )
    return p


def test_commentary_pointers_list_only_permitted_editions_and_open_by_number() -> None:
    eng = LearningEngine(_with_commentary())
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    r = eng.step(s, cmd("commentary"))
    assert len(r.state.commentary) == 1
    t = texts(r.output)
    assert "1. Synth Commentary on Genesis 1:1" in t and "Blocked" not in t
    o = eng.step(r.state, cmd("open 1"))
    assert o.output.quotes()[0].text == "synthetic gloss words here"
    assert o.state.position == "Genesis 1:1"  # opening a pointer does not move the learner


def test_commentary_none_and_invalid_open() -> None:
    eng = LearningEngine(full_port())
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    assert "No commentary pointers" in prompts(eng.step(s, cmd("commentary")).output)[0]
    assert "not one of the numbered pointers" in prompts(eng.step(s, cmd("open 1")).output)[0]


# ---- glossary ---------------------------------------------------------------------------------


def test_glossary_commands_carry_the_label_and_never_a_definition() -> None:
    g = Glossary([GlossaryGroup(group_id="widgets", variants=("widget", "widgets", "gadget"))])
    eng = LearningEngine(full_port(), glossary=g)
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:2").state  # text mentions "widgets"
    r = eng.step(s, cmd("terms"))
    item = r.output.items[0]
    assert isinstance(item, GlossaryItem) and item.refs == ("Genesis 1:2",)
    assert "engineering glossary, not rabbi reviewed" in texts(r.output)
    lk = eng.step(s, cmd("glossary gadget"))
    assert isinstance(lk.output.items[0], GlossaryItem)


def test_glossary_absent_or_no_match_is_a_fixed_prompt() -> None:
    eng = LearningEngine(full_port())
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    assert "No glossary terms" in prompts(eng.step(s, cmd("terms")).output)[0]
    assert "No glossary entry" in prompts(eng.step(s, cmd("glossary shabbos")).output)[0]


# ---- chavruta quiz ----------------------------------------------------------------------------


def _quiz(eng: LearningEngine, ref: str = "Genesis 1:1") -> SessionState:
    s = eng.start(SID, Track.CHUMASH, ref).state
    return eng.step(s, cmd("quiz me")).state


def test_quiz_starts_with_a_say_question_built_from_the_pointer(engine: LearningEngine) -> None:
    s = engine.start(SID, Track.CHUMASH, "Genesis 1:1").state
    r = engine.step(s, cmd("quiz me"))
    t = texts(r.output)
    assert "every question comes from the source text" in t
    assert "What does Genesis 1:1 say?" in t
    assert r.state.quiz is not None and r.state.quiz.asked == 1
    assert not r.output.quotes()  # the answer is not given away


def test_say_question_is_not_graded_and_reveals_the_verbatim_text(engine: LearningEngine) -> None:
    s = _quiz(engine)
    r = engine.step(s, cmd("it says something about widgets", in_quiz=True))
    assert "I do not grade open answers" in texts(r.output)
    assert r.output.quotes()[0].text == "synthetic alpha beta gamma delta"
    assert r.state.quiz is not None and r.state.quiz.graded == 0


def test_cloze_flow_correct_wrong_and_show(engine: LearningEngine) -> None:
    s = _quiz(engine)
    s = engine.step(s, cmd("show", in_quiz=True)).state  # reveal SAY
    s = engine.step(s, cmd("skip", in_quiz=True)).state  # -> cloze at Genesis 1:2
    assert (
        s.quiz is not None and s.quiz.kind.value == "cloze" and s.quiz.cursor_ref == "Genesis 1:2"
    )
    q = s.quiz
    assert q.blank_index is not None
    words = ["second", "synthetic", "sentence", "about", "widgets"]
    right = words[q.blank_index]
    ok = engine.step(s, cmd(right.upper(), in_quiz=True))
    assert "matches the word in this edition" in texts(ok.output)
    assert ok.state.quiz is not None and (ok.state.quiz.graded, ok.state.quiz.matched) == (1, 1)
    wrong = engine.step(s, cmd("zzzz", in_quiz=True))
    assert "not the word in this edition" in texts(wrong.output)
    assert wrong.output.quotes()[0].text == "second synthetic sentence about widgets"
    assert wrong.state.quiz is not None and (wrong.state.quiz.graded, wrong.state.quiz.matched) == (
        1,
        0,
    )
    shown = engine.step(s, cmd("show", in_quiz=True))
    assert shown.state.quiz is not None and shown.state.quiz.graded == 0


def test_cloze_masked_text_is_the_source_with_one_word_hidden(engine: LearningEngine) -> None:
    s = _quiz(engine)
    s = engine.step(s, cmd("skip", in_quiz=True)).state
    r = s
    assert r.quiz is not None
    out = engine.step(engine.start(SID, Track.CHUMASH, "Genesis 1:1").state, cmd("quiz me")).output
    # Build the cloze directly by skipping the first question
    cloze = engine.step(_quiz(engine), cmd("skip", in_quiz=True)).output
    item = cloze.items[0]
    assert item.kind == "question" and out is not None
    assert item.masked_text.count("____") == 1  # type: ignore[union-attr]
    original = ["second", "synthetic", "sentence", "about", "widgets"]
    shown = item.masked_text.split(" ")  # type: ignore[union-attr]
    assert len(shown) == len(original)
    assert sum(1 for a, b in zip(shown, original, strict=True) if a != b) == 1


def test_next_segment_question_reveals_the_following_segment(engine: LearningEngine) -> None:
    s = _quiz(engine)
    for _ in range(2):  # SAY -> CLOZE -> NEXT_SEGMENT
        s = engine.step(s, cmd("skip", in_quiz=True)).state
    assert s.quiz is not None and s.quiz.kind.value == "next-segment"
    r = engine.step(s, cmd("show", in_quiz=True))
    assert "The segment after Genesis 1:3 is Genesis 2:1" in texts(r.output)
    assert r.output.quotes()[0].ref == "Genesis 2:1"


def test_stop_quiz_gives_counts_only_and_leaves_position(engine: LearningEngine) -> None:
    s = _quiz(engine, "Genesis 1:2")
    r = engine.step(s, cmd("stop quiz", in_quiz=True))
    assert r.state.quiz is None and r.state.position == "Genesis 1:2"
    assert "Questions asked: 1. Fill-in words matched: 0 of 0." in texts(r.output)


def test_quiz_ends_when_the_text_ends(engine: LearningEngine) -> None:
    s = _quiz(engine, "Genesis 2:2")
    r = engine.step(s, cmd("skip", in_quiz=True))
    assert r.state.quiz is None and "Questions asked: 1" in texts(r.output)


def test_other_commands_are_blocked_during_a_quiz_but_progress_works(
    engine: LearningEngine,
) -> None:
    s = _quiz(engine)
    blocked = engine.step(s, cmd("next"))
    assert blocked.state == s and "A quiz is running" in prompts(blocked.output)[0]
    assert "Segments read" in prompts(engine.step(s, cmd("progress")).output)[0]


def test_quiz_commands_outside_a_quiz_are_not_understood(engine: LearningEngine) -> None:
    s = engine.start(SID, Track.CHUMASH, "Genesis 1:1").state
    r = engine.step(s, ParsedCommand(command=Command.SHOW))
    assert r.state == s and "did not understand" in prompts(r.output)[0]


def test_quiz_skips_segments_that_cannot_be_shown() -> None:
    p = FakePort()
    p.add([("Genesis 1:1", "synthetic alpha beta gamma delta")], license="CC-BY-SA")
    p.add(
        [
            ("Genesis 1:1", "synthetic alpha beta gamma delta"),
            ("Genesis 1:2", "second synthetic words here"),
        ],
        version_title=ED_B,
    )
    eng = LearningEngine(p, config=LearningConfig(preferred_editions=(ED_B,)))
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    r = eng.step(s, cmd("quiz me"))
    assert r.state.quiz is not None


def test_quiz_with_nothing_displayable_ends_with_a_summary() -> None:
    p = FakePort()
    p.add([("Genesis 1:1", "a b")])  # too short to be a meaningful quotation
    eng = LearningEngine(p)
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    r = eng.step(s, cmd("quiz me"))
    assert r.state.quiz is None and "cannot form a question" in texts(r.output)


# ---- explanations: drafts go to review only ---------------------------------------------------


class _Explainer:
    def __init__(self, result: object) -> None:
        self.result = result
        self.seen: list[tuple[str, str]] = []

    def draft(self, ref: str, text: str) -> InternalDraft | None:
        self.seen.append((ref, text))
        return self.result  # type: ignore[return-value]


def test_explanation_goes_to_the_review_queue_and_never_to_the_user() -> None:
    draft = InternalDraft(
        origin="model", source_refs=("Genesis 1:1",), draft_text="UNREVIEWED-EXPLANATION-TEXT"
    )
    sink = InMemoryReviewQueue()
    ex = _Explainer(draft)
    eng = LearningEngine(full_port(), explainer=ex, review_sink=sink)
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    r = eng.step(s, cmd("explain"))
    assert sink.drafts() == (draft,) and ex.seen == [
        ("Genesis 1:1", "synthetic alpha beta gamma delta")
    ]
    out = texts(r.output)
    assert "UNREVIEWED-EXPLANATION-TEXT" not in out and "review queue" in out
    assert not r.output.quotes()


def test_explain_without_explainer_or_sink_is_unavailable() -> None:
    s = LearningEngine(full_port()).start(SID, Track.CHUMASH, "Genesis 1:1").state
    r = LearningEngine(full_port()).step(s, cmd("explain"))
    assert "not available" in prompts(r.output)[0]
    eng = LearningEngine(full_port(), explainer=_Explainer(None))
    assert "not available" in prompts(eng.step(s, cmd("explain")).output)[0]


def test_an_explainer_returning_plain_text_fails_closed() -> None:
    sink = InMemoryReviewQueue()
    eng = LearningEngine(full_port(), explainer=_Explainer("free text"), review_sink=sink)
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    r = eng.step(s, cmd("explain"))
    assert "showing nothing" in prompts(r.output)[0] and sink.drafts() == ()


# ---- fail-closed, privacy, determinism --------------------------------------------------------


def test_a_failing_port_shows_a_fixed_error_and_keeps_the_state(engine: LearningEngine) -> None:
    s = engine.start(SID, Track.CHUMASH, "Genesis 1:1").state
    bad = FakePort()
    bad.fail = True
    eng = LearningEngine(bad)
    r = eng.step(s, cmd("next"))
    assert r.state == s and "showing nothing" in prompts(r.output)[0]
    r2 = eng.start(SID, Track.CHUMASH, "Genesis 1:1")
    assert not r2.output.quotes() and "showing nothing" in prompts(r2.output)[0]


@pytest.mark.parametrize("bad", ["15550000001", "+15550000001", "short", "x" * 65, "has space id"])
def test_session_ids_must_be_opaque_tokens(bad: str) -> None:
    with pytest.raises(ValidationError):
        SessionState(session_id=bad, track=Track.CHUMASH, position="Genesis 1:1")


def test_state_never_holds_message_text() -> None:
    eng = LearningEngine(
        full_port(), glossary=Glossary([GlossaryGroup(group_id="g", variants=("synthetic",))])
    )
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    sentinel = "SENTINEL-USER-TEXT"
    for text in (f"goto {sentinel}", f"glossary {sentinel}", sentinel, "quiz me"):
        s = eng.step(s, cmd(text)).state
    s = eng.step(s, cmd(sentinel, in_quiz=True)).state
    s = eng.step(s, cmd(f"{sentinel} {sentinel}", in_quiz=True)).state
    assert sentinel not in s.model_dump_json()
    assert s.quiz is not None and s.visited


def test_state_roundtrips_through_json() -> None:
    eng = LearningEngine(_with_commentary())
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    s = eng.step(s, cmd("commentary")).state
    s = eng.step(s, cmd("quiz me")).state
    again = SessionState.model_validate_json(s.model_dump_json())
    assert again == s


def test_session_store_put_get_erase() -> None:
    store = InMemorySessionStore()
    s = LearningEngine(full_port()).start(SID, Track.CHUMASH, "Genesis 1:1").state
    store.put(s)
    assert store.get(SID) == s
    assert store.erase(SID) and store.get(SID) is None and not store.erase(SID)


def test_visited_history_is_bounded() -> None:
    rows = [(f"Genesis 1:{i}", f"synthetic segment number {i} words") for i in range(1, 260)]
    p = FakePort()
    p.add(rows)
    eng = LearningEngine(p)
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
    for _ in range(250):
        s = eng.step(s, cmd("next")).state
    assert len(s.visited) == 200 and s.segments_read == 251


def test_same_inputs_give_identical_outputs() -> None:
    def run() -> str:
        eng = LearningEngine(full_port())
        s = eng.start(SID, Track.CHUMASH, "Genesis 1:1").state
        outs = []
        for t in ("next", "commentary", "quiz me", "skip"):
            r = eng.step(s, cmd(t, in_quiz=s.quiz is not None))
            s = r.state
            outs.append(r.output.model_dump_json())
        return json.dumps(outs)

    assert run() == run()


def test_every_quote_in_a_full_session_has_refs_and_a_permitted_licence_label() -> None:
    eng = LearningEngine(_with_commentary())
    s = eng.start(SID, Track.CHUMASH, "Genesis 1:1")
    seen: list[QuoteItem] = list(s.output.quotes())
    state = s.state
    for t in (
        "commentary",
        "open 1",
        "next",
        "next",
        "next",
        "back",
        "quiz me",
        "show",
        "skip",
        "show",
    ):
        r = eng.step(state, cmd(t, in_quiz=state.quiz is not None))
        state = r.state
        seen.extend(r.output.quotes())
        assert all(len(c) <= 3500 for c in render_plain(r.output))
    assert len(seen) >= 6
    for q in seen:
        assert q.ref and q.edition.license_class in DISPLAY_CLASSES
        assert classify_license(q.edition.license_label) is q.edition.license_class
        assert q.edition.attribution
