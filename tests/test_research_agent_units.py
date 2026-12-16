"""Unit tests of the agent's deterministic helpers: understanding, cues, queries, sufficiency."""

from __future__ import annotations

import pytest

from myrabbi.research.cues import opposite_of, scan_cues
from myrabbi.research.dossier_v2 import QueryKind
from myrabbi.research.queries import (
    base_ref_of_commentary,
    build_initial_queries,
    contradiction_queries,
    dedupe,
    expand_query,
    feedback_terms,
    lexicon_variants,
    relaxed_queries,
    tightened_queries,
)
from myrabbi.research.sufficiency import Thresholds, assess, concept_cover
from myrabbi.research.understanding import (
    detect_requested_authorities,
    rewrite_followup,
    split_sub_questions,
    understand,
)
from myrabbi.retrieval.lexicon import Lexicon, TermGroup

HE = "אלא"  # a Hebrew word used only as a synthetic token


def test_stopwords_are_dropped_from_content() -> None:
    u = understand("What does the synthetic widget say about gadgets?")
    assert u.content == ("synthetic", "widget", "gadgets")
    assert u.language == "en"


def test_language_detection() -> None:
    assert understand(f"{HE} {HE}").language == "he"
    assert understand(f"widgets {HE}").language == "mixed"


def test_follow_up_detection_needs_context() -> None:
    assert not understand("and gadgets?").is_followup
    assert understand("and gadgets?", ("synthetic widgets",)).is_followup
    long_q = "synthetic widgets gadgets gizmos doodads thingamajigs"
    assert not understand(long_q, ("x y",)).is_followup


def test_follow_up_rewrite_adds_context_words_only_when_there_are_some() -> None:
    assert rewrite_followup(("gadgets",), ("tell me about synthetic widgets",)) == (
        "gadgets synthetic widgets"
    )
    assert rewrite_followup(("gadgets",), ()) == ""
    assert rewrite_followup(("widgets",), ("synthetic widgets",)) == "widgets synthetic"


def test_sub_questions_only_when_the_question_really_splits() -> None:
    q = "synthetic widgets and synthetic gadgets"
    assert len(split_sub_questions(q, ("synthetic", "widgets", "gadgets"), 3)) == 2
    assert split_sub_questions("synthetic widgets", ("synthetic", "widgets"), 3) == ()
    assert len(split_sub_questions("a1 widgets? b2 gadgets? c3 gizmos? d4 doodads?", (), 2)) == 2


def test_requested_authority_is_matched_on_exact_tokens() -> None:
    u = understand("What does Rashi say on widgets")
    assert [a.key for a in detect_requested_authorities(u.tokens)] == ["rashi"]
    assert detect_requested_authorities(understand("rashiful widgets").tokens) == ()
    he = understand("רש״י על widgets")
    assert [a.key for a in detect_requested_authorities(he.tokens)] == ["rashi"]


def test_several_authorities_can_be_requested() -> None:
    u = understand("compare rashi and ramban on widgets")
    assert {a.key for a in detect_requested_authorities(u.tokens)} == {"rashi", "ramban"}


# ---- cues --------------------------------------------------------------------------------------


def test_english_cues_are_found_with_exact_offsets() -> None:
    text = "it is allowed, but if the widget breaks, except on Shabbat, unless told otherwise"
    cues = {c.cue_id: text[c.start : c.end] for c in scan_cues(text)}
    assert cues == {"but-if": "but if", "except": "except", "unless": "unless"}


def test_cues_ignore_cantillation_and_points_but_offsets_index_the_original() -> None:
    text = "x אָלָא אִם y"
    (m,) = scan_cues(text)
    assert m.cue_id == "he-unless" and text[m.start : m.end].startswith("אָ")
    assert text[m.start : m.end].endswith("ם")


def test_no_cue_means_no_flag() -> None:
    assert scan_cues("synthetic widgets are discussed here first") == []


def test_cue_matches_are_capped_and_ordered() -> None:
    text = " ".join(["unless"] * 20)
    got = scan_cues(text, max_matches=3)
    assert len(got) == 3 and [c.start for c in got] == sorted(c.start for c in got)


def test_polarity_opposites_are_symmetric() -> None:
    assert opposite_of("permitted") == "forbidden" and opposite_of("forbidden") == "permitted"
    assert opposite_of("widgets") is None


# ---- queries -----------------------------------------------------------------------------------

LEX = Lexicon([TermGroup("g", frozenset({"widgets", "vidjets", "וידגט"}), ())])


def test_lexicon_variants_one_per_script() -> None:
    u = understand("synthetic widgets")
    got = lexicon_variants(u.tokens, u.content, LEX, 5)
    assert [(s.kind, s.text) for s in got] == [
        (QueryKind.VARIANT_HEBREW, "synthetic וידגט"),
        (QueryKind.VARIANT_LATIN, "synthetic vidjets"),
    ]


def test_lexicon_variants_respect_the_cap_and_need_a_trigger() -> None:
    u = understand("synthetic widgets")
    assert len(lexicon_variants(u.tokens, u.content, LEX, 1)) == 1
    assert lexicon_variants(u.tokens, u.content, Lexicon([]), 5) == []
    u2 = understand("nothing relevant here")
    assert lexicon_variants(u2.tokens, u2.content, LEX, 5) == []


def test_initial_queries_are_ordered_and_deduplicated() -> None:
    q = "what does rashi say about synthetic widgets and synthetic widgets"
    u = understand(q)
    specs = build_initial_queries(
        q, u, detect_requested_authorities(u.tokens), LEX, (), max_variants=2
    )
    kinds = [s.kind for s in specs]
    assert kinds[0] is QueryKind.BASE
    assert kinds.index(QueryKind.AUTHORITY) > kinds.index(QueryKind.BASE)
    assert len({s.text.casefold() for s in specs}) == len(specs)


def test_dedupe_is_by_normalised_form() -> None:
    from myrabbi.research.queries import QuerySpec

    got = dedupe(
        [
            QuerySpec("Synthetic Widgets", QueryKind.BASE),
            QuerySpec("synthetic  widgets!", QueryKind.BASE),
        ]
    )
    assert len(got) == 1


def test_feedback_terms_are_frequent_long_and_new() -> None:
    text = "alpha alpha alpha beta beta of the gamma delta"
    assert feedback_terms(text, {"alpha"}, 2) == ["beta", "delta"]
    assert feedback_terms(text, set(), 1) == ["alpha"]


def test_expand_query_adds_group_members_and_feedback() -> None:
    groups = {g.group_id: g for g in LEX.groups}
    got = expand_query(["synthetic"], ["g"], "lorem lorem ipsum", groups)
    assert got.split()[0] == "synthetic" and "lorem" in got.split()
    assert expand_query(["synthetic"], [], "", groups) == ""


def test_relaxed_queries_drop_unsupported_tokens_first() -> None:
    got = relaxed_queries(["alpha", "beta", "gamma"], {"alpha", "beta"})
    assert got[0] == "alpha beta"
    assert relaxed_queries(["alpha"], set()) == []


def test_tightened_queries_are_adjacent_pairs_for_three_or_more_words() -> None:
    assert tightened_queries(["a1", "b2", "c3"]) == ["a1 b2", "b2 c3"]
    assert tightened_queries(["a1", "b2"]) == []


@pytest.mark.parametrize(
    ("ref", "base"),
    [
        ("Rashi on Genesis 1:1:1", "Genesis 1:1"),
        ("Gloss on Synth 1:2:3", "Synth 1:2"),
        ("Genesis 1:1", None),
        ("Rashi on Genesis", None),
    ],
)
def test_base_of_a_commentary_ref_comes_from_ref_structure_only(ref: str, base: str | None) -> None:
    assert base_ref_of_commentary(ref) == base


def test_contradiction_queries_flip_polarity_first() -> None:
    qs = contradiction_queries(["synthetic", "permitted"], "en", 3)
    assert qs[0].text == "synthetic forbidden"
    assert all(q.kind is QueryKind.CONTRADICTION for q in qs) and len(qs) == 3


def test_contradiction_queries_use_hebrew_cues_first_for_hebrew_questions() -> None:
    en = contradiction_queries(["widgets"], "en", 1)[0].text
    he = contradiction_queries(["widgets"], "he", 1)[0].text
    assert "disagree" in en and "disagree" not in he


# ---- sufficiency -------------------------------------------------------------------------------


def test_sufficiency_requires_all_conditions() -> None:
    th = Thresholds()
    ok, unmet = assess(
        top_coverage=0.9,
        n_independent_works=2,
        n_primary=1,
        n_commentary=1,
        n_codified=0,
        thresholds=th,
    )
    assert ok and unmet == ()
    ok, unmet = assess(
        top_coverage=0.1,
        n_independent_works=1,
        n_primary=0,
        n_commentary=0,
        n_codified=0,
        thresholds=th,
    )
    assert not ok
    assert unmet == (
        "coverage-below-min",
        "too-few-independent-works",
        "no-primary-text",
        "no-commentary",
    )


def test_codified_text_counts_as_a_primary_text_for_sufficiency() -> None:
    ok, _ = assess(
        top_coverage=0.9,
        n_independent_works=2,
        n_primary=0,
        n_commentary=1,
        n_codified=1,
        thresholds=Thresholds(),
    )
    assert ok


def test_concept_cover_counts_exact_and_inflected_matches() -> None:
    doc = {"widgets", "gadget", "הדבר"}
    concepts = [
        frozenset({"widgets"}),
        frozenset({"gadgets"}),  # plural of a token in the document
        frozenset({"דבר"}),  # Hebrew word with a one-letter clitic in the document
        frozenset({"zeppelin"}),
    ]
    assert concept_cover(concepts, doc) == (3, 4)


def test_concept_cover_of_nothing_is_zero_of_zero() -> None:
    assert concept_cover([], {"x"}) == (0, 0)
