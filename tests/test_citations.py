"""Invalid citations must be rejected - deterministically, with no fuzzy matching."""

from __future__ import annotations

import pytest

from myrabbi.citations import Citation, CitationFailure, CitationVerifier, normalize_text
from myrabbi.sources import LicenseClass, LicensePolicy
from tests.conftest import SegmentFactory, StoreFactory

EDITION = "Synthetic Edition"


def cite(
    ref: str = "TestFixture 1:1", quote: str = "alpha beta", version: str = EDITION
) -> Citation:
    return Citation(ref=ref, version_title=version, quote=quote)


def test_exact_substring_is_valid(verifier: CitationVerifier) -> None:
    assert verifier.verify(cite()).ok


def test_full_text_quote_is_valid(verifier: CitationVerifier) -> None:
    assert verifier.verify(cite(quote="synthetic alpha beta gamma")).ok


def test_hebrew_exact_quote_is_valid(verifier: CitationVerifier) -> None:
    assert verifier.verify(cite(ref="TestFixture 2:1", quote="שלום")).ok


def test_html_and_whitespace_are_normalised(verifier: CitationVerifier) -> None:
    # stored: "<b>delta</b>   epsilon\nzeta"
    assert verifier.verify(cite(ref="TestFixture 1:2", quote="delta epsilon zeta")).ok


def test_unknown_reference_rejected(verifier: CitationVerifier) -> None:
    r = verifier.verify(cite(ref="TestFixture 99:99"))
    assert not r.ok
    assert r.failure is CitationFailure.UNKNOWN_SOURCE


def test_wrong_edition_rejected(verifier: CitationVerifier) -> None:
    r = verifier.verify(cite(version="Some Other Edition"))
    assert r.failure is CitationFailure.UNKNOWN_SOURCE


def test_fabricated_quote_rejected(verifier: CitationVerifier) -> None:
    r = verifier.verify(cite(quote="this sentence does not exist in the source"))
    assert r.failure is CitationFailure.QUOTE_NOT_FOUND


@pytest.mark.parametrize(
    "near_miss",
    [
        "alpha  gamma",  # words skipped
        "alpha betta",  # one-letter edit: no fuzzy matching
        "Alpha beta",  # case change
        "beta alpha",  # reordered
        "alpha beta gamma delta",  # extends beyond stored text
    ],
)
def test_near_misses_are_not_accepted(verifier: CitationVerifier, near_miss: str) -> None:
    assert verifier.verify(cite(quote=near_miss)).failure is CitationFailure.QUOTE_NOT_FOUND


def test_hebrew_altered_letter_rejected(verifier: CitationVerifier) -> None:
    assert not verifier.verify(cite(ref="TestFixture 2:1", quote="שלים עולם")).ok


@pytest.mark.parametrize(
    ("ref", "quote", "version"),
    [
        ("", "alpha", EDITION),
        ("   ", "alpha", EDITION),
        ("TestFixture 1:1", "", EDITION),
        ("TestFixture 1:1", "    ", EDITION),
        ("TestFixture 1:1", "alpha", ""),
        ("TestFixture\x001:1", "alpha", EDITION),
    ],
)
def test_malformed_citations_rejected(
    verifier: CitationVerifier, ref: str, quote: str, version: str
) -> None:
    r = verifier.verify(Citation(ref=ref, version_title=version, quote=quote))
    assert r.failure is CitationFailure.MALFORMED


def test_sql_injection_style_ref_is_just_an_unknown_ref(verifier: CitationVerifier) -> None:
    r = verifier.verify(cite(ref="x' OR '1'='1"))
    assert r.failure is CitationFailure.UNKNOWN_SOURCE


def test_license_not_quotable_blocks_citation(
    segment_factory: SegmentFactory, store_factory: StoreFactory
) -> None:
    # Storable but not quotable: indexing allowed, verbatim reproduction not.
    policy = LicensePolicy(
        storable=frozenset({LicenseClass.CC_BY_NC}), quotable=frozenset({LicenseClass.CC0})
    )
    store = store_factory(policy)
    store.add(segment_factory(license="CC-BY-NC"))
    r = CitationVerifier(store).verify(cite())
    assert r.failure is CitationFailure.LICENSE_NOT_QUOTABLE


def test_normalize_text_is_idempotent_and_nfc() -> None:
    decomposed = "é"  # e + combining acute
    assert normalize_text(decomposed) == "é"
    once = normalize_text("<i>a</i>  b")
    assert normalize_text(once) == once == "a b"
