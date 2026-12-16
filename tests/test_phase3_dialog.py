"""Phase 3 architect defect: dialogue authorization (regression tests written BEFORE the fix).

Original failure (Phase 2 ``OutboundAuthorizer.dialog(text)``): ANY string was sealed as a notice
unless it contained a detected authority phrase or an unverified curly-quoted passage. So
``dialog("The halacha is that you may do this on Shabbat")`` was a sealed, deliverable message that
bypassed every verification layer. The conversation system could therefore carry substantive
religious content around the verifier.

Correction: the authorizer accepts only a typed ``DialogReply`` (category + trusted template id +
typed slot values). It renders the text itself from the registered template; the caller cannot
supply the text. Explanations, reviewed answers and emergency notices have no dialog template at
all and are refused here: they exist only on their own verified/fixed paths.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from myrabbi.citations import Citation
from myrabbi.validation.answer import has_authority_claim
from myrabbi.validation.dialog import (
    TEMPLATES,
    DialogCategory,
    DialogError,
    DialogReply,
    DialogTemplate,
    Slot,
    render,
)
from myrabbi.verification.binding import VerificationBindingError
from myrabbi.verification.wiring import VerificationStack

FORBIDDEN_CATEGORIES = {
    DialogCategory.EXPLANATION,
    DialogCategory.REVIEWED_ANSWER,
    DialogCategory.EMERGENCY,
}


# ---- the original failure --------------------------------------------------------------------------


def test_arbitrary_text_can_no_longer_be_sealed(stack: VerificationStack) -> None:
    for text in (
        "The halacha is that you may do this on Shabbat.",
        "plain text without quotes",
        "Explanation: the Rambam rules that it is permitted.",
        "",
    ):
        with pytest.raises((VerificationBindingError, TypeError)):
            stack.authorizer.dialog(text)  # type: ignore[arg-type]


def test_a_reply_naming_an_unregistered_template_is_refused(stack: VerificationStack) -> None:
    with pytest.raises(VerificationBindingError):
        stack.authorizer.dialog(DialogReply("made.up.template", {}))


def test_the_caller_cannot_choose_the_text_only_template_and_slots(
    stack: VerificationStack,
) -> None:
    out = stack.authorizer.dialog(DialogReply("admin.help", {}))
    assert out.kind == "notice" and out.text == render("admin.help", {})
    with pytest.raises(VerificationBindingError):  # unexpected slot: there is no free-text escape
        stack.authorizer.dialog(DialogReply("admin.help", {"text": "The halacha is X."}))


def test_no_template_exists_for_explanations_reviewed_answers_or_emergencies() -> None:
    assert {t.category for t in TEMPLATES.values()}.isdisjoint(FORBIDDEN_CATEGORIES)


def test_a_forbidden_category_is_refused_even_if_a_template_were_registered(
    stack: VerificationStack, monkeypatch: pytest.MonkeyPatch
) -> None:
    for cat in FORBIDDEN_CATEGORIES:
        bad = DialogTemplate(id="x.bad", category=cat, body="Anything.", slots={})
        monkeypatch.setitem(TEMPLATES, "x.bad", bad)
        with pytest.raises(VerificationBindingError, match="category"):
            stack.authorizer.dialog(DialogReply("x.bad", {}))


# ---- every template is trusted text ------------------------------------------------------------------


def test_every_template_declares_a_category_and_no_template_claims_authority() -> None:
    assert len(TEMPLATES) >= 30
    for t in TEMPLATES.values():
        assert isinstance(t.category, DialogCategory)
        assert not has_authority_claim(t.body), t.id


def test_only_quotation_templates_contain_curly_quotes_and_they_need_a_verified_quote() -> None:
    for t in TEMPLATES.values():
        has_curly = "“" in t.body or "”" in t.body
        assert has_curly == (t.category is DialogCategory.QUOTATION), t.id
        if t.category is DialogCategory.QUOTATION:
            assert any(k is Slot.QUOTE for k in t.slots.values()), t.id


def test_each_template_renders_with_valid_values_and_rejects_missing_ones() -> None:
    samples = {
        Slot.ECHO: "synthetic value",
        Slot.REF: "TestFixture 1:1",
        Slot.INT: 3,
        Slot.BLOCK: ("line one", "line two"),
        Slot.DATA: '{"k": "v"}',
        Slot.PROMPT: None,  # exercised separately
        Slot.QUOTE: None,
    }
    for t in TEMPLATES.values():
        if any(k in (Slot.PROMPT, Slot.QUOTE) for k in t.slots.values()):
            continue
        params = {n: samples[k] for n, k in t.slots.items()}
        render(t.id, params)
        for name in t.slots:
            partial = {n: v for n, v in params.items() if n != name}
            with pytest.raises(DialogError):
                render(t.id, partial)


# ---- slots cannot smuggle religious content -----------------------------------------------------------


def test_echoed_user_text_cannot_forge_a_quotation_or_bidi_spoof() -> None:
    e = next(t for t in TEMPLATES.values() if Slot.ECHO in t.slots.values())
    name = next(n for n, k in e.slots.items() if k is Slot.ECHO)
    others = {n: ("x" if k is Slot.ECHO else None) for n, k in e.slots.items() if n != name}
    if any(v is None for v in others.values()):
        pytest.skip("template has non-echo slots")
    text = render(e.id, {name: "see “Berakhot 2a: it is permitted” ‮evil‬", **others})
    assert "“" not in text and "”" not in text
    assert "‮" not in text and "‬" not in text


def test_echo_slot_is_short_one_line_and_an_authority_claim_is_withheld() -> None:
    e = TEMPLATES["onboarding.custom_confirm"]
    long = render(e.id, {"wording": "x" * 5000})
    assert len(long) < 600
    assert "line1 line2" in render(e.id, {"wording": "line1\nline2"})
    claim = render(e.id, {"wording": "As your rabbi, I rule that it is permitted"})
    assert not has_authority_claim(claim) and "withheld" in claim


def test_block_slots_are_bounded() -> None:
    t = next(t for t in TEMPLATES.values() if Slot.BLOCK in t.slots.values())
    name = next(n for n, k in t.slots.items() if k is Slot.BLOCK)
    others = {n: "x" for n, k in t.slots.items() if k is Slot.ECHO}
    with pytest.raises(DialogError):
        render(t.id, {name: tuple(f"line {i}" for i in range(500)), **others})


def test_clarifying_prompts_must_be_trusted_prompts(stack: VerificationStack) -> None:
    ok = "Did you eat meat in the last few hours (yes / no / not sure)?"
    stack.authorizer.register_prompts([ok])
    assert "meat" in stack.authorizer.dialog(DialogReply("clarify.ask", {"prompt": ok})).text
    with pytest.raises(VerificationBindingError):
        stack.authorizer.dialog(
            DialogReply("clarify.ask", {"prompt": "The halacha is that waiting is optional?"})
        )


# ---- quotations -----------------------------------------------------------------------------------------


def test_quotation_requires_a_verified_quote(stack: VerificationStack) -> None:
    quiz = DialogReply(
        "quiz.question",
        {"options": ("A) TestFixture 1:1", "B) TestFixture 1:2")},
        quotes=(
            Citation(
                ref="TestFixture 1:1",
                version_title="Synthetic Edition",
                quote="synthetic alpha beta",
            ),
        ),
    )
    out = stack.authorizer.dialog(quiz)
    assert "“synthetic alpha beta”" in out.text
    fake = dataclasses.replace(
        quiz,
        quotes=(
            Citation(
                ref="TestFixture 1:1", version_title="Synthetic Edition", quote="made up words"
            ),
        ),
    )
    with pytest.raises(VerificationBindingError):
        stack.authorizer.dialog(fake)
    wrong_edition = dataclasses.replace(
        quiz,
        quotes=(
            Citation(
                ref="TestFixture 1:1",
                version_title="Some Other Edition",
                quote="synthetic alpha beta",
            ),
        ),
    )
    with pytest.raises(VerificationBindingError):
        stack.authorizer.dialog(wrong_edition)


def test_a_quotation_template_without_any_quote_is_refused(stack: VerificationStack) -> None:
    with pytest.raises(VerificationBindingError):
        stack.authorizer.dialog(DialogReply("quiz.question", {"options": ("A) x", "B) y")}))


def test_non_quotation_template_with_a_quote_attached_is_refused(stack: VerificationStack) -> None:
    c = Citation(ref="TestFixture 1:1", version_title="Synthetic Edition", quote="synthetic alpha")
    with pytest.raises(VerificationBindingError):
        stack.authorizer.dialog(DialogReply("admin.help", {}, quotes=(c,)))


# ---- conversation integration ---------------------------------------------------------------------------


def test_every_conversation_reply_is_a_typed_template_reply(tmp_path: Path) -> None:
    from myrabbi.conversation.demo import build_world

    w = build_world(tmp_path)
    try:
        seen: list[str] = []
        real = w.processor._authorizer.dialog

        def spy(reply: DialogReply, **kw: str) -> object:
            assert isinstance(reply, DialogReply)
            seen.append(reply.template)
            return real(reply, **kw)

        w.processor._authorizer.dialog = spy  # type: ignore[method-assign,assignment]
        for t in ("hi", "yes", "Sephardic", "skip", "skip", "skip", "english", "short", "yes"):
            w.say("+15550000001", t)
        for t in ("show my profile", "help", "export my data", "quiz me", "stop"):
            w.say("+15550000001", t)
        assert seen and all(TEMPLATES[x].category not in FORBIDDEN_CATEGORIES for x in seen)
    finally:
        w.close()


def test_a_conversation_that_returns_untyped_text_fails_closed(tmp_path: Path) -> None:
    from myrabbi.conversation.demo import build_world

    w = build_world(tmp_path)
    try:

        class Rogue:
            def handle(self, ctx: object, text: str) -> object:
                return "The halacha is that this is permitted."  # not a DialogReply

        w.processor._conversation = Rogue()  # type: ignore[assignment]
        out = w.say("+15550000001", "hello there")
        assert all("halacha" not in x.casefold() for x in out)
    finally:
        w.close()
