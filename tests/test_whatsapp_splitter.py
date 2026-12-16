"""Splitting a SEALED text into WhatsApp-sized parts on safe boundaries."""

from __future__ import annotations

import pytest

from myrabbi.transport.whatsapp import UnsplittableMessageError, split_sealed_text
from myrabbi.transport.whatsapp.splitter import TEXT_LIMIT_UTF16, framing, utf16_len

LQ, RQ = "\N{LEFT DOUBLE QUOTATION MARK}", "\N{RIGHT DOUBLE QUOTATION MARK}"
HEB = "בראשית ברא אלהים את השמים ואת הארץ"


def words(n: int, w: str = "alpha") -> str:
    return " ".join(f"{w}{i}" for i in range(n))


def joined(parts: tuple[object, ...]) -> str:
    return "".join(p.content for p in parts)  # type: ignore[attr-defined]


def test_short_text_is_a_single_unframed_part() -> None:
    (p,) = split_sealed_text("hello")
    assert (p.index, p.total, p.content) == (1, 1, "hello")
    assert p.wire_text() == "hello"  # no numbering on a single part


def test_text_at_exact_limit_is_not_split() -> None:
    text = "a" * (TEXT_LIMIT_UTF16 - 1) + " "
    assert len(split_sealed_text(text)) == 1


def test_long_text_split_concatenates_to_original_and_each_wire_part_fits() -> None:
    text = words(2500)
    parts = split_sealed_text(text)
    assert len(parts) >= 2
    assert joined(parts) == text  # THE invariant: slices only, nothing rewritten
    for p in parts:
        assert utf16_len(p.wire_text()) <= TEXT_LIMIT_UTF16
        assert p.wire_text().startswith(framing(p.index, p.total))
        assert p.total == len(parts)


def test_numbering_format_is_i_of_n() -> None:
    parts = split_sealed_text(words(2500))
    assert f"(1/{len(parts)})" in parts[0].wire_text()
    assert [p.index for p in parts] == list(range(1, len(parts) + 1))


def test_prefers_paragraph_boundaries() -> None:
    para = words(300)
    text = "\n\n".join(para for _ in range(6))
    parts = split_sealed_text(text)
    assert joined(parts) == text
    for p in parts[:-1]:
        assert p.content.endswith("\n\n")


def test_quotation_is_never_split() -> None:
    quote = LQ + words(400, "q") + RQ  # ~2.4k chars
    text = words(250, "pre") + " " + quote + " " + words(250, "post")
    parts = split_sealed_text(text)
    assert joined(parts) == text
    assert len(parts) >= 2
    for p in parts:
        assert p.content.count(LQ) == p.content.count(RQ)


def test_quote_longer_than_limit_fails_closed() -> None:
    quote = LQ + words(1500, "q") + RQ  # > 4096 chars, must stay whole
    with pytest.raises(UnsplittableMessageError):
        split_sealed_text("intro " + quote + " outro")


def test_unterminated_quote_protects_the_rest_of_the_text() -> None:
    text = "start " + LQ + words(1500, "q")
    with pytest.raises(UnsplittableMessageError):
        split_sealed_text(text)


def test_hebrew_rtl_text_split_on_word_boundaries() -> None:
    text = " ".join(HEB for _ in range(400))
    parts = split_sealed_text(text)
    assert joined(parts) == text
    for p in parts[:-1]:
        assert p.content.endswith(" ")  # cut after a space, never inside a word
    for p in parts:
        assert p.content.split()[0] in HEB.split()


def test_never_splits_inside_bidi_isolate_or_override() -> None:
    rli, pdi = "\N{RIGHT-TO-LEFT ISOLATE}", "\N{POP DIRECTIONAL ISOLATE}"
    isolated = rli + words(500, "iso") + pdi  # ~3.4k chars
    text = words(300, "a") + " " + isolated + " " + words(300, "b")
    parts = split_sealed_text(text)
    assert joined(parts) == text
    for p in parts:
        assert p.content.count(rli) == p.content.count(pdi)


def test_unbalanced_bidi_control_forbids_cuts_after_it() -> None:
    text = words(100) + " \N{RIGHT-TO-LEFT OVERRIDE} " + words(2000)
    with pytest.raises(UnsplittableMessageError):
        split_sealed_text(text)


def test_emoji_zwj_sequence_and_combining_marks_stay_together() -> None:
    family = "\N{MAN}\N{ZERO WIDTH JOINER}\N{WOMAN}\N{ZERO WIDTH JOINER}\N{GIRL}"
    # Force a cut candidate right before a ZWJ-joined emoji by making the text a single run
    # of "word<space>family" tokens; every part must contain complete families only.
    text = " ".join(f"w{i} {family}" for i in range(1500))
    parts = split_sealed_text(text)
    assert joined(parts) == text
    for p in parts:
        assert p.content.count("\N{MAN}") == p.content.count("\N{GIRL}")
        assert not p.content.startswith("\N{ZERO WIDTH JOINER}")


def test_utf16_length_counts_astral_emoji_as_two_units() -> None:
    assert utf16_len("a") == 1 and utf16_len("\N{GRINNING FACE}") == 2
    # 2100 emoji tokens: 2100*(2+1) = 6300 units > 4096 although only 4199 code points
    text = " ".join("\N{GRINNING FACE}" for _ in range(2100))
    parts = split_sealed_text(text)
    assert len(parts) == 2 and all(utf16_len(p.wire_text()) <= TEXT_LIMIT_UTF16 for p in parts)


def test_lone_surrogate_and_empty_text_are_refused() -> None:
    with pytest.raises(UnsplittableMessageError):
        split_sealed_text("bad \ud800 text")
    with pytest.raises(UnsplittableMessageError):
        split_sealed_text("   \n ")


def test_token_without_boundary_fails_closed() -> None:
    with pytest.raises(UnsplittableMessageError):
        split_sealed_text("x" * 5000)


def test_too_many_parts_fails_closed() -> None:
    with pytest.raises(UnsplittableMessageError):
        split_sealed_text(words(20000), max_parts=3)


def test_double_digit_part_numbering_still_fits() -> None:
    parts = split_sealed_text(words(4500), max_parts=40)
    assert len(parts) >= 10
    assert all(utf16_len(p.wire_text()) <= TEXT_LIMIT_UTF16 for p in parts)
    assert joined(parts) == words(4500)


def test_trailing_whitespace_stays_with_the_text() -> None:
    text = words(2500) + "\n\n"
    assert joined(split_sealed_text(text)) == text


def test_huge_text_is_rejected_cheaply_before_scanning() -> None:
    with pytest.raises(UnsplittableMessageError):
        split_sealed_text("word " * 2_000_000, max_parts=10)
