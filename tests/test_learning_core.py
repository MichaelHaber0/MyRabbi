"""Learning layer building blocks: refs, templates, gate, glossary, drafts, renderer, chavruta
helpers. SYNTHETIC fixtures only."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from myrabbi.learning import (
    GLOSSARY_LABEL,
    EditionLabel,
    Glossary,
    GlossaryItem,
    InMemoryReviewQueue,
    InternalDraft,
    LearningError,
    LearningOutput,
    PromptItem,
    QuestionItem,
    QuestionKind,
    QuoteItem,
    Track,
    chavruta,
    render_plain,
    require_sendable,
)
from myrabbi.learning.gating import displayable, license_allowed
from myrabbi.learning.glossary import GlossaryGroup, to_item
from myrabbi.learning.models import BLANK
from myrabbi.learning.refs import parse_ref
from myrabbi.learning.render import split_text
from myrabbi.learning.templates import TEMPLATES, prompt, render_prompt
from myrabbi.sources.license import LicenseClass, LicensePolicy
from myrabbi.validation.outbound import DISCLAIMER
from tests.learning_helpers import ED_A, FakePort

# ---- refs -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("track", "ref"),
    [
        (Track.CHUMASH, "Genesis 1:1"),
        (Track.CHUMASH, "Deuteronomy 34:12"),
        (Track.MISHNAH, "Mishnah Berakhot 1:1"),
        (Track.GEMARA, "Berakhot 2a:1"),
        (Track.GEMARA, "Bava Kamma 10b:3"),
        (Track.HALACHA, "Synthetic Code, Part One 3:2"),
        (Track.HALACHA, "Mishnah Berurah 1:1"),
    ],
)
def test_valid_refs_parse_per_track(track: Track, ref: str) -> None:
    p = parse_ref(track, ref)
    assert p is not None and p.canonical() == ref


@pytest.mark.parametrize(
    ("track", "ref"),
    [
        (Track.CHUMASH, "Isaiah 1:1"),
        (Track.CHUMASH, "Genesis 0:1"),
        (Track.CHUMASH, "Genesis 1"),
        (Track.CHUMASH, "Genesis 1:\n1"),
        (Track.MISHNAH, "Mishnah Berurah 1:1"),
        (Track.MISHNAH, "Berakhot 1:1"),
        (Track.GEMARA, "Berakhot 2c:1"),
        (Track.GEMARA, "Berakhot 2:1"),
        (Track.HALACHA, "Genesis 1:1"),
        (Track.HALACHA, "Mishnah Berakhot 1:1"),
        (Track.HALACHA, "x" * 400 + " 1:1"),
        (Track.HALACHA, ""),
    ],
)
def test_wrong_shapes_are_refused(track: Track, ref: str) -> None:
    assert parse_ref(track, ref) is None


def test_gemara_ref_without_segment_normalises_to_first_segment() -> None:
    p = parse_ref(Track.GEMARA, "Berakhot 2a")
    assert p is not None and p.canonical() == "Berakhot 2a:1"


def test_work_restriction_applies() -> None:
    assert parse_ref(Track.CHUMASH, "Genesis 1:1", works=frozenset({"Exodus"})) is None
    assert parse_ref(Track.CHUMASH, "Exodus 1:1", works=frozenset({"Exodus"})) is not None


def test_section_arithmetic() -> None:
    g = parse_ref(Track.GEMARA, "Berakhot 2a:2")
    assert g is not None
    assert g.next_section_start() == "Berakhot 2b:1"
    assert g.section_start() == "Berakhot 2a:1"
    g2 = parse_ref(Track.GEMARA, "Berakhot 2b:4")
    assert g2 is not None and g2.next_section_start() == "Berakhot 3a:1"
    c = parse_ref(Track.CHUMASH, "Genesis 1:3")
    assert c is not None and c.next_section_start() == "Genesis 2:1"
    assert c.section_ref() == "Genesis 1"


# ---- templates ------------------------------------------------------------------------------


def test_every_template_has_wellformed_slots_and_is_ascii() -> None:
    for tid, text in TEMPLATES.items():
        assert text.isascii(), tid
        assert text.count("{") == text.count("}") == len(re.findall(r"\{[a-z_]+\}", text)), tid


def test_halacha_notice_embeds_the_standard_disclaimer() -> None:
    assert DISCLAIMER in TEMPLATES["halacha.notice"]


def test_prompt_requires_exact_slots() -> None:
    with pytest.raises(LearningError):
        prompt("nav.end_of_text")  # missing {ref}
    with pytest.raises(LearningError):
        prompt("nav.end_of_text", ref="Genesis 1:1", extra="x")
    with pytest.raises(LearningError):
        prompt("no.such.template")


@pytest.mark.parametrize("bad", ["", " pad", "a\nb", "a{b}", "x‮y", "y" * 301])
def test_slot_values_are_validated_not_repaired(bad: str) -> None:
    with pytest.raises(LearningError):
        prompt("nav.end_of_text", ref=bad)


def test_render_prompt_revalidates_hand_built_items() -> None:
    forged = PromptItem(template_id="nav.end_of_text", slots=(("ref", "ok"), ("note", "free text")))
    with pytest.raises(LearningError):
        render_prompt(forged)
    assert render_prompt(prompt("nav.end_of_text", ref="Genesis 1:1")).startswith("There is no")


# ---- gate -----------------------------------------------------------------------------------


def _port(text: str = "synthetic alpha beta gamma", license: str = "Public Domain") -> FakePort:
    p = FakePort()
    p.add([("Genesis 1:1", text)], license=license)
    return p


@pytest.mark.parametrize("lic", ["Public Domain", "CC0", "CC-BY", "CC-BY-4.0"])
def test_permitted_licences_display_with_attribution(lic: str) -> None:
    d = displayable(_port(license=lic), "Genesis 1:1", ED_A)
    assert d.quote is not None and d.failure is None
    q = d.quote
    assert q.edition.license_label == lic and "synthetic://fixture" in q.edition.attribution
    assert q.ref == "Genesis 1:1" and q.edition.version_title == ED_A


@pytest.mark.parametrize(
    "lic", ["CC-BY-SA", "CC-BY-NC", "CC-BY-NC-SA", "CC-BY-ND", "Copyright Publisher", "mystery", ""]
)
def test_other_licences_are_refused(lic: str) -> None:
    d = displayable(_port(license=lic or "x"), "Genesis 1:1", ED_A)
    assert d.quote is None and d.failure == "license-not-allowed"


def test_share_alike_stays_blocked_even_under_a_policy_that_allows_it() -> None:
    sa_policy = LicensePolicy.from_classes({LicenseClass.CC_BY_SA, LicenseClass.CC_BY})
    p = FakePort(policy=sa_policy)
    p.add([("Genesis 1:1", "synthetic alpha beta gamma")], license="CC-BY-SA")
    assert not license_allowed(sa_policy, "CC-BY-SA")
    assert displayable(p, "Genesis 1:1", ED_A).failure == "license-not-allowed"


def test_rights_hold_label_is_refused() -> None:
    p = _port(license="RIGHTS-HOLD: conflicting rights evidence")
    assert displayable(p, "Genesis 1:1", ED_A).failure == "rights-hold"
    assert not license_allowed(LicensePolicy(), "RIGHTS-HOLD: public domain")


def test_license_is_also_bounded_by_the_port_policy() -> None:
    strict = LicensePolicy.from_classes({LicenseClass.PUBLIC_DOMAIN})
    p = FakePort(policy=strict)
    p.add([("Genesis 1:1", "synthetic alpha beta gamma")], license="CC-BY")
    assert displayable(p, "Genesis 1:1", ED_A).quote is None


def test_overlong_segment_is_refused_never_truncated() -> None:
    long_text = " ".join(["synthetic"] * 600)  # > 4000 characters
    assert len(long_text) > 4000
    assert displayable(_port(long_text), "Genesis 1:1", ED_A).failure == "too-long"


def test_invisible_formatting_is_refused() -> None:
    d = displayable(_port("synthetic ‮alpha beta gamma"), "Genesis 1:1", ED_A)
    assert d.quote is None


def test_html_and_whitespace_are_display_normalised_only() -> None:
    d = displayable(_port("<b>synthetic</b>   alpha\nbeta gamma"), "Genesis 1:1", ED_A)
    assert d.quote is not None and d.quote.text == "synthetic alpha beta gamma"


def test_missing_segment_and_wrong_edition() -> None:
    p = _port()
    assert displayable(p, "Genesis 9:9", ED_A).failure == "not-found"
    assert displayable(p, "Genesis 1:1", "Other Edition").failure == "not-found"


def test_port_exception_is_a_refusal() -> None:
    p = _port()
    p.fail = True
    assert displayable(p, "Genesis 1:1", ED_A).failure == "port-error"


def test_meaningless_one_letter_segment_is_refused() -> None:
    assert displayable(_port("a b"), "Genesis 1:1", ED_A).quote is None


# ---- models ---------------------------------------------------------------------------------


def test_edition_label_rejects_blocked_licence_classes() -> None:
    with pytest.raises(ValidationError):
        EditionLabel(
            version_title="x",
            language="en",
            license_label="CC-BY-SA",
            license_class=LicenseClass.CC_BY_SA,
            attribution="a",
        )
    with pytest.raises(ValidationError):  # label and class disagree
        EditionLabel(
            version_title="x",
            language="en",
            license_label="CC-BY-SA",
            license_class=LicenseClass.CC_BY,
            attribution="a",
        )


def _label() -> EditionLabel:
    return EditionLabel(
        version_title="x",
        language="en",
        license_label="CC0",
        license_class=LicenseClass.CC0,
        attribution="a",
    )


def test_question_item_cloze_needs_exactly_one_blank() -> None:
    ok = QuestionItem(
        question_kind=QuestionKind.CLOZE,
        template_id="question.cloze",
        ref="r",
        edition=_label(),
        masked_text=f"a {BLANK} c",
    )
    assert ok.masked_text is not None
    for bad in (None, "no blank", f"{BLANK} {BLANK}"):
        with pytest.raises(ValidationError):
            QuestionItem(
                question_kind=QuestionKind.CLOZE,
                template_id="question.cloze",
                ref="r",
                edition=_label(),
                masked_text=bad,
            )
    with pytest.raises(ValidationError):
        QuestionItem(
            question_kind=QuestionKind.SAY,
            template_id="question.say",
            ref="r",
            edition=_label(),
            masked_text="x",
        )


def test_quote_item_rejects_invisible_characters() -> None:
    with pytest.raises(ValidationError):
        QuoteItem(ref="r", work="w", edition=_label(), text="a‏b", segment_sha256="0" * 64)


# ---- glossary -------------------------------------------------------------------------------


def test_default_lexicon_loads_and_looks_up_variants() -> None:
    g = Glossary.load()
    assert len(g) > 100
    groups = g.lookup("Shabbos")
    assert groups and groups[0].group_id == "shabbat"
    assert "shabbat" in groups[0].variants  # original strings are kept for display


def test_glossary_lookup_unknown_and_degenerate_terms() -> None:
    g = Glossary.load()
    assert g.lookup("zzzz-not-a-term") == ()
    assert g.lookup("") == ()
    assert g.lookup("x" * 200) == ()
    assert g.lookup("a") == ()  # one/two-letter Latin triggers are ignored as ambiguous


def test_glossary_returns_all_groups_never_picks_one() -> None:
    g = Glossary(
        [
            GlossaryGroup(group_id="one", variants=("shared", "alpha")),
            GlossaryGroup(group_id="two", variants=("shared", "beta")),
        ]
    )
    assert [x.group_id for x in g.lookup("shared")] == ["one", "two"]


def test_glossary_terms_in_text_and_limit() -> None:
    g = Glossary([GlossaryGroup(group_id=f"g{i}", variants=(f"term{i}word",)) for i in range(10)])
    text = " ".join(f"term{i}word" for i in range(10))
    assert len(g.terms_in(text)) == 6
    assert len(g.terms_in(text, limit=3)) == 3
    assert g.terms_in("nothing here") == ()


def test_glossary_phrase_variants_match() -> None:
    g = Glossary([GlossaryGroup(group_id="p", variants=("jewish law", "halacha"))])
    assert g.terms_in("they study Jewish   Law daily")
    assert not g.terms_in("jewish only")


def test_glossary_item_always_carries_the_fixed_label() -> None:
    item = to_item(GlossaryGroup(group_id="p", variants=("x" * 3,)))
    assert item.label == GLOSSARY_LABEL
    with pytest.raises(ValidationError):
        GlossaryItem(group_id="p", variants=("xxx",), label="rabbi approved")


def test_malformed_lexicon_file_fails_closed(tmp_path: Path) -> None:
    bad = tmp_path / "terms.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(LearningError):
        Glossary.load(bad)


# ---- drafts ---------------------------------------------------------------------------------


def _draft() -> InternalDraft:
    return InternalDraft(
        origin="model",
        generator="fake-model",
        source_refs=("Genesis 1:1",),
        draft_text="SECRET-DRAFT",
    )


def test_internal_draft_withholds_text_and_cannot_be_sealed() -> None:
    d = _draft()
    assert "SECRET-DRAFT" not in str(d) and "SECRET-DRAFT" not in repr(d)
    assert d.can_seal is False
    assert d.status == "INTERNAL-DRAFT-NOT-REVIEWED"


def test_require_sendable_rejects_drafts_anywhere_in_a_container() -> None:
    with pytest.raises(LearningError):
        require_sendable(_draft())
    with pytest.raises(LearningError):
        require_sendable(["ok", (_draft(),)])
    require_sendable(["ok", ("fine",)])


def test_a_draft_cannot_be_placed_in_a_learning_output() -> None:
    with pytest.raises(ValidationError):
        LearningOutput(items=(_draft(),))


def test_renderer_refuses_drafts() -> None:
    with pytest.raises(LearningError):
        render_plain(_draft())  # type: ignore[arg-type]


def test_review_queue_accepts_only_drafts_and_exposes_review_component() -> None:
    q = InMemoryReviewQueue()
    q.submit(_draft())
    assert len(q.drafts()) == 1
    comp = q.drafts()[0].as_review_component()
    assert set(comp) == {"kind", "origin", "generator", "text"} and comp["origin"] == "model"
    with pytest.raises(LearningError):
        q.submit("plain text")  # type: ignore[arg-type]


def test_draft_requires_source_refs_and_bounded_text() -> None:
    with pytest.raises(ValidationError):
        InternalDraft(origin="model", source_refs=(), draft_text="x")
    with pytest.raises(ValidationError):
        InternalDraft(origin="model", source_refs=("r",), draft_text="x" * 6001)


# ---- renderer -------------------------------------------------------------------------------


def _quote(text: str) -> QuoteItem:
    return QuoteItem(
        ref="Genesis 1:1", work="W", edition=_label(), text=text, segment_sha256="0" * 64
    )


def test_split_text_roundtrips_on_whitespace() -> None:
    text = " ".join(f"word{i}" for i in range(500))
    parts = split_text(text, 120)
    assert all(len(p) <= 120 for p in parts) and " ".join(parts) == text


def test_split_text_hard_split_never_separates_a_combining_mark() -> None:
    text = "a" + "b́" * 200  # one long token with combining acute accents
    parts = split_text(text, 51)
    assert "".join(parts) == text
    assert all(not p.startswith("́") for p in parts)


def test_render_short_output_is_one_chunk_with_attribution() -> None:
    out = LearningOutput(
        items=(_quote("synthetic alpha beta"), prompt("nav.not_found", ref="x 1:1"))
    )
    chunks = render_plain(out)
    assert len(chunks) == 1
    assert "Genesis 1:1 [x]" in chunks[0] and "Source: a" in chunks[0]


def test_render_long_quote_splits_and_every_part_is_attributed() -> None:
    text = " ".join(f"word{i}" for i in range(1500))
    chunks = render_plain(LearningOutput(items=(_quote(text),)), max_chars=900)
    assert len(chunks) > 3 and all(len(c) <= 900 for c in chunks)
    bodies = []
    for c in chunks:
        head, body, foot = c.split("\n")
        assert head.startswith("Genesis 1:1 [x] (part ") and foot == "Source: a"
        bodies.append(body)
    assert " ".join(bodies) == text


def test_render_packs_small_blocks_and_respects_the_limit() -> None:
    items = tuple(prompt("nav.not_found", ref=f"Genesis 1:{i}") for i in range(1, 80))
    chunks = render_plain(LearningOutput(items=items), max_chars=400)
    assert len(chunks) > 1 and all(len(c) <= 400 for c in chunks)
    assert "\n\n".join(chunks).count("I have no text") == 79


def test_render_rejects_tiny_limits() -> None:
    with pytest.raises(LearningError):
        render_plain(LearningOutput(items=()), max_chars=10)


def test_render_glossary_and_question_blocks() -> None:
    q = QuestionItem(
        question_kind=QuestionKind.CLOZE,
        template_id="question.cloze",
        ref="Genesis 1:1",
        edition=_label(),
        masked_text=f"one {BLANK} three",
    )
    g = to_item(GlossaryGroup(group_id="grp", variants=("alpha", "beta")))
    text = "\n\n".join(render_plain(LearningOutput(items=(q, g))))
    assert f"one {BLANK} three" in text and "Source: a" in text
    assert GLOSSARY_LABEL in text and "not a definition" in text


# ---- chavruta helpers -----------------------------------------------------------------------


def test_blank_choice_is_deterministic_and_inside_the_text() -> None:
    text = "synthetic alpha beta gamma delta"
    a = chavruta.choose_blank("Genesis 1:1", ED_A, text)
    b = chavruta.choose_blank("Genesis 1:1", ED_A, text)
    assert a == b and a is not None
    masked = chavruta.mask(text, a)
    assert masked.count(BLANK) == 1 and len(masked.split(" ")) == len(text.split(" "))


def test_blank_never_hides_short_words_or_numbers() -> None:
    assert chavruta.cloze_candidates("a to be 123 xx") == ()
    assert chavruta.choose_blank("r", "e", "a to be") is None


def test_grading_uses_the_stored_word_after_search_normalisation() -> None:
    text = "synthetic alpha beta gamma"
    assert chavruta.grade(text, 1, "ALPHA")
    assert chavruta.grade(text, 1, "  alpha ")
    assert not chavruta.grade(text, 1, "beta")
    assert not chavruta.grade(text, 1, "")
    assert not chavruta.grade(text, 1, "alpha" * 40)


def test_grading_ignores_hebrew_points() -> None:
    text = "בְּרֵאשִׁית ברא אלהים"
    assert chavruta.grade(text, 0, "בראשית")
