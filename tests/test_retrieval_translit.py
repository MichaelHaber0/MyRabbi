"""Transliteration skeleton keys (recall device only; see D-065)."""

from __future__ import annotations

import pytest

from myrabbi.retrieval.translit import hebrew_keys, latin_keys


@pytest.mark.parametrize(
    ("latin", "hebrew"),
    [
        ("halacha", "הלכה"),
        ("halakha", "הלכה"),
        ("halakhah", "הלכה"),
        ("gemara", "גמרא"),
        ("guemara", "גמרא"),
        ("shabbat", "שבת"),
        ("shabbos", "שבת"),
        ("tefillin", "תפילין"),
        ("tefilin", "תפילין"),
        ("kiddush", "קידוש"),
        ("kidush", "קידוש"),
        ("brachot", "ברכות"),
        ("berachot", "ברכות"),
        ("berachos", "ברכות"),
        ("chametz", "חמץ"),
        ("hametz", "חמץ"),
        ("chanukah", "חנוכה"),
        ("hanukkah", "חנוכה"),
        ("hashem", "השם"),
        ("elohim", "אלהים"),
        ("vayikra", "ויקרא"),
        ("bereshit", "בראשית"),
        ("shemot", "שמות"),
    ],
)
def test_variant_spellings_share_a_key_with_the_hebrew_word(latin: str, hebrew: str) -> None:
    assert latin_keys(latin) & hebrew_keys(hebrew), (latin, hebrew)


def test_distinct_words_do_not_share_keys() -> None:
    assert not (latin_keys("shabbat") & hebrew_keys("פסח"))
    assert not (latin_keys("pesach") & hebrew_keys("שבת"))


def test_degenerate_inputs_yield_nothing() -> None:
    assert latin_keys("") == set()
    assert latin_keys("a") == set()
    assert hebrew_keys("") == set()
    assert hebrew_keys("123") == set()


def test_final_letter_forms_are_folded() -> None:
    assert hebrew_keys("ברכות") == hebrew_keys("ברכות".replace("ת", "ת"))
    assert hebrew_keys("שלום") == hebrew_keys("שלומ")
