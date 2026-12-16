"""Query analysis, morphology and terminology lexicon (pure functions; no corpus needed)."""

from __future__ import annotations

from myrabbi.hebrew.normalize import search_form
from myrabbi.retrieval.analysis import QType, analyze
from myrabbi.retrieval.lexicon import default_lexicon
from myrabbi.retrieval.morph import english_variants, hebrew_variants


def test_stopwords_removed_but_content_kept() -> None:
    a = analyze("What does the Torah say about wearing tefillin on shabbat?")
    assert "what" not in a.content and "the" not in a.content
    assert {"tefillin", "shabbat", "wearing"} <= set(a.content)


def test_question_types() -> None:
    assert QType.HALACHA in analyze("Is it permitted to cook on Shabbat?").qtypes
    assert QType.GEMARA in analyze("What is the sugya in the gemara about found objects?").qtypes
    assert QType.PRAYER_MINHAG in analyze("Which blessing do I say before bread?").qtypes
    assert analyze("Who was swallowed by a great fish?").qtypes == (QType.VERSE,)


def test_authority_detection_is_routing_only() -> None:
    a = analyze("What does Rashi say about the first verse of Genesis?")
    assert a.authority_prefixes == ("Rashi on ",)
    assert QType.AUTHORITY in a.qtypes
    assert analyze("What is the first verse of Genesis?").authority_prefixes == ()


def test_followup_inherits_context_terms_only_when_short() -> None:
    a = analyze("And what does Rashi add?", ("Why did Cain kill Abel?",))
    assert a.is_followup and "cain" in a.context_content
    b = analyze("Why did Cain kill Abel? Explain the whole story in detail please", ("x",))
    assert not b.is_followup


def test_hebrew_clitic_and_plural_variants() -> None:
    v = hebrew_variants(search_form("המלך"))
    assert search_form("מלך") in v
    assert search_form("למלך") in v
    w = hebrew_variants(search_form("ברכות"))
    assert search_form("ברכה") in w


def test_english_variants() -> None:
    v = english_variants("swallowed")
    assert {"swallow", "swallowing", "swallows"} <= v
    assert "mice" not in v
    assert "study" in english_variants("studies")


def test_lexicon_links_spellings_and_languages() -> None:
    lex = default_lexicon()
    for spelling in ("halakha", "halacha", search_form("הלכה")):
        ids = {g.group_id for g in lex.match([spelling])}
        assert "halacha" in ids, spelling
    shabbat_ids = {g.group_id for g in lex.match(["shabbos"])}
    assert "shabbat" in shabbat_ids
    phrase_ids = {g.group_id for g in lex.match(["jewish", "law"])}
    assert "halacha" in phrase_ids


def test_lexicon_ignores_ambiguous_short_latin_triggers() -> None:
    lex = default_lexicon()
    assert lex.match(["oc"]) == []
    assert lex.match(["mb"]) == []
