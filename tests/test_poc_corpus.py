"""PoC corpus: committed data validates, and the fetcher enforces the license gate offline."""

from __future__ import annotations

import json
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from scripts.fetch_poc_corpus import build, request_url, segment_from_response

from myrabbi.citations import Citation, CitationVerifier, normalize_text
from myrabbi.errors import SourceRejectedError
from myrabbi.sources import LicenseClass, classify_license
from tests.conftest import StoreFactory

POC = Path(__file__).resolve().parent.parent / "data" / "poc"
NOW = datetime(2026, 12, 13, tzinfo=UTC)


# ---- committed corpus --------------------------------------------------------


def test_committed_corpus_loads_through_the_license_gate(store_factory: StoreFactory) -> None:
    store = store_factory()
    n = store.load_jsonl(POC / "corpus.jsonl")
    assert n == 9 == store.count()


def test_every_committed_segment_has_full_metadata_and_allowed_license(
    store_factory: StoreFactory,
) -> None:
    store = store_factory()
    store.load_jsonl(POC / "corpus.jsonl")
    for line in (POC / "corpus.jsonl").read_text(encoding="utf-8").splitlines():
        raw = json.loads(line)
        seg = store.get(raw["ref"], raw["edition"]["version_title"])
        assert seg is not None
        assert seg.edition.provider == "sefaria" and seg.edition.language in {"he", "en"}
        assert seg.edition.version_source and seg.provenance.url
        assert classify_license(seg.edition.license) in {
            LicenseClass.PUBLIC_DOMAIN,
            LicenseClass.CC0,
            LicenseClass.CC_BY,
            LicenseClass.CC_BY_SA,
        }


def test_original_hebrew_text_is_preserved_exactly(store_factory: StoreFactory) -> None:
    store = store_factory()
    store.load_jsonl(POC / "corpus.jsonl")
    seg = store.get("Genesis 1:1", "Tanach with Ta'amei Hamikra")
    assert seg is not None
    # Niqqud and cantillation are preserved in storage (not silently stripped).
    marks = [c for c in seg.text if unicodedata.category(c) == "Mn"]
    assert len(marks) > 10


def test_real_hebrew_quote_verifies_and_altered_one_fails(store_factory: StoreFactory) -> None:
    store = store_factory()
    store.load_jsonl(POC / "corpus.jsonl")
    v = CitationVerifier(store)
    seg = store.get("Genesis 1:1", "Tanach with Ta'amei Hamikra")
    assert seg is not None
    quote = normalize_text(seg.text)[:25]
    ok = Citation(ref=seg.ref, version_title=seg.edition.version_title, quote=quote)
    assert v.verify(ok).ok
    # A pointed verse quoted without its niqqud is NOT accepted (exact matching; see
    # SOURCE_POLICY.md: unpointed-match mode is an open Phase 1 decision).
    stripped = "".join(c for c in quote if unicodedata.category(c) != "Mn")
    assert not v.verify(
        Citation(ref=seg.ref, version_title=seg.edition.version_title, quote=stripped)
    ).ok


def test_share_alike_editions_are_excluded_by_default_policy(store_factory: StoreFactory) -> None:
    # Hebrew Bavli/Mishneh Torah/MAM exist on Sefaria only as CC-BY-SA or NC; the default
    # policy therefore leaves a documented Hebrew/Aramaic coverage gap (SOURCE_POLICY.md).
    store = store_factory()
    store.load_jsonl(POC / "corpus.jsonl")
    assert store.get("Berakhot 2a:1", "Wikisource Talmud Bavli") is None
    assert store.get("Genesis 1:1", "Miqra according to the Masorah") is None


def test_negative_controls_are_recorded_and_were_rejected() -> None:
    rejected = json.loads((POC / "rejected.json").read_text(encoding="utf-8"))
    assert len(rejected) == 5
    assert {r["license_class"] for r in rejected} == {
        "proprietary",
        "cc-by-nc",
        "unknown",
        "cc-by-sa",
    }
    assert "text" not in rejected[0]  # rejected text is never stored


# ---- fetcher logic, offline --------------------------------------------------


def api_response(
    ref: str, title: str, license: str, text: str = "synthetic text"
) -> dict[str, Any]:
    return {
        "ref": ref,
        "indexTitle": "Synthetic Work",
        "versions": [
            {
                "versionTitle": title,
                "language": "he",
                "license": license,
                "versionSource": "https://example.invalid/src",
                "text": text,
            }
        ],
    }


def manifest(*items: dict[str, str]) -> dict[str, Any]:
    return {"api_base": "https://example.invalid/api/", "items": list(items)}


def item(role: str, title: str = "Ed") -> dict[str, str]:
    return {"ref": "X 1:1", "language": "he", "version_title": title, "role": role}


def test_request_url_uses_language_family_and_underscores() -> None:
    url = request_url("https://s/api/", "Genesis 1:1", "he", "Miqra according to the Masorah")
    assert "version=hebrew%7CMiqra_according_to_the_Masorah" in url


def test_expected_item_with_good_license_is_accepted() -> None:
    accepted, rejected = build(
        manifest(item("expect")), lambda url: api_response("X 1:1", "Ed", "CC0"), NOW
    )
    assert len(accepted) == 1 and rejected == []


def test_negative_control_is_rejected_and_not_returned() -> None:
    accepted, rejected = build(
        manifest(item("negative_control")),
        lambda url: api_response("X 1:1", "Ed", "CC-BY-NC"),
        NOW,
    )
    assert accepted == [] and rejected[0]["license_class"] == "cc-by-nc"


def test_negative_control_that_gets_accepted_aborts_the_run() -> None:
    with pytest.raises(SourceRejectedError, match="negative control was ACCEPTED"):
        build(
            manifest(item("negative_control")), lambda url: api_response("X 1:1", "Ed", "CC0"), NOW
        )


def test_expected_item_with_bad_license_aborts_the_run() -> None:
    with pytest.raises(SourceRejectedError):
        build(manifest(item("expect")), lambda url: api_response("X 1:1", "Ed", "Copyright"), NOW)


@pytest.mark.parametrize(
    "bad",
    [
        {"error": "Could not find title"},
        {"ref": "X 1:1", "versions": []},  # edition not returned
        {
            "ref": "X 1:1",
            "versions": [
                {"versionTitle": "Ed", "language": "he", "license": "CC0", "text": ["a", "b"]}
            ],
        },  # not a single segment
        {
            "ref": "X 1:1",
            "versions": [{"versionTitle": "Ed", "language": "he", "license": "CC0", "text": "   "}],
        },
    ],
)
def test_unusable_api_responses_fail_closed(bad: dict[str, Any]) -> None:
    with pytest.raises(SourceRejectedError):
        segment_from_response(
            bad, language="he", version_title="Ed", url="https://x.invalid/", fetched_at=NOW
        )


def test_missing_license_in_api_response_is_rejected_cleanly() -> None:
    with pytest.raises(SourceRejectedError):
        segment_from_response(
            api_response("X 1:1", "Ed", ""),
            language="he",
            version_title="Ed",
            url="https://x.invalid/",
            fetched_at=NOW,
        )


def test_missing_edition_source_in_api_response_is_rejected_cleanly() -> None:
    data = api_response("X 1:1", "Ed", "CC0")
    data["versions"][0]["versionSource"] = ""
    with pytest.raises(SourceRejectedError):
        segment_from_response(
            data, language="he", version_title="Ed", url="https://x.invalid/", fetched_at=NOW
        )


def test_attribution_file_is_in_sync_with_corpus() -> None:
    from scripts.render_attribution import OUT, render

    assert OUT.read_text(encoding="utf-8") == render(), (
        "ATTRIBUTION.md is stale: run `uv run python scripts/render_attribution.py`"
    )
