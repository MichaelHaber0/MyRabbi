"""Invalid source licenses and missing source information."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from myrabbi.errors import SourceRejectedError
from myrabbi.sources import LicenseClass, LicensePolicy, SourceStore, classify_license
from tests.conftest import SegmentFactory, StoreFactory, make_segment

# ---- license classification -------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Public Domain", LicenseClass.PUBLIC_DOMAIN),
        ("PD", LicenseClass.PUBLIC_DOMAIN),  # label actually used by Sefaria for some editions
        ("public domain", LicenseClass.PUBLIC_DOMAIN),
        ("CC0", LicenseClass.CC0),
        ("CC-BY", LicenseClass.CC_BY),
        ("CC-BY-SA", LicenseClass.CC_BY_SA),
        ("CC-BY-NC", LicenseClass.CC_BY_NC),
        ("CC-BY-NC-SA", LicenseClass.CC_BY_NC_SA),
        ("CC-BY-ND", LicenseClass.CC_BY_ND),
        ("Copyright: Publisher, all rights reserved", LicenseClass.PROPRIETARY),
        ("Used with permission", LicenseClass.PROPRIETARY),
        ("", LicenseClass.UNKNOWN),
        ("   ", LicenseClass.UNKNOWN),
        ("something-nobody-has-heard-of", LicenseClass.UNKNOWN),
        (None, LicenseClass.UNKNOWN),
    ],
)
def test_classify_license(raw: str | None, expected: LicenseClass) -> None:
    assert classify_license(raw) is expected


def test_nc_and_sa_are_not_confused_with_plain_cc_by() -> None:
    # Ordering bug guard: "CC-BY-NC-SA" must never degrade to CC-BY (which is allowed).
    assert classify_license("CC-BY-NC-SA") is not LicenseClass.CC_BY
    assert classify_license("CC-BY-NC") is not LicenseClass.CC_BY


# ---- license enforcement at the store ---------------------------------------


@pytest.mark.parametrize(
    "bad_license",
    [
        "All rights reserved",
        "Copyright: Some Publisher",
        "CC-BY-SA",  # share-alike scope for derived corpora is an open legal question
        "CC-BY-NC",  # excluded by default policy pending legal decision
        "CC-BY-NC-SA",
        "CC-BY-ND",
        "totally-unknown-license",
    ],
)
def test_invalid_license_is_rejected_and_not_stored(
    bad_license: str, segment_factory: SegmentFactory, store_factory: StoreFactory
) -> None:
    store = store_factory()
    seg = segment_factory(license=bad_license)
    with pytest.raises(SourceRejectedError):
        store.add(seg)
    assert store.count() == 0
    assert store.get(seg.ref, seg.edition.version_title) is None


@pytest.mark.parametrize("ok", ["Public Domain", "PD", "CC0", "CC-BY"])
def test_allowed_licenses_are_stored(
    ok: str, segment_factory: SegmentFactory, store_factory: StoreFactory
) -> None:
    store = store_factory()
    store.add(segment_factory(license=ok))
    assert store.count() == 1


def test_policy_is_explicit_and_changeable_only_by_construction(
    segment_factory: SegmentFactory, store_factory: StoreFactory
) -> None:
    permissive = store_factory(
        LicensePolicy.from_classes({LicenseClass.CC_BY_NC, LicenseClass.CC0})
    )
    permissive.add(segment_factory(license="CC-BY-NC"))
    assert permissive.count() == 1
    # SA can be admitted only by an explicit, reviewed policy decision.
    sa_ok = store_factory(LicensePolicy.from_classes({LicenseClass.CC_BY_SA}))
    sa_ok.add(segment_factory(license="CC-BY-SA"))
    assert sa_ok.count() == 1
    with pytest.raises(ValidationError):
        permissive.policy.storable = frozenset()  # type: ignore[misc]  # frozen


def test_unknown_class_is_never_allowed_even_if_listed() -> None:
    policy = LicensePolicy.from_classes({LicenseClass.UNKNOWN})
    assert not policy.may_store(LicenseClass.UNKNOWN)
    assert not policy.may_quote(LicenseClass.UNKNOWN)


# ---- missing source information ---------------------------------------------


def _valid_payload() -> dict[str, Any]:
    return make_segment().model_dump(mode="json")


@pytest.mark.parametrize(
    "field_path",
    [
        ("ref",),
        ("work",),
        ("text",),
        ("edition",),
        ("provenance",),
        ("edition", "version_title"),
        ("edition", "version_source"),
        ("edition", "license"),
        ("edition", "provider"),
        ("edition", "language"),
        ("provenance", "url"),
        ("provenance", "snapshot"),
        ("provenance", "content_sha256"),
        ("provenance", "fetched_at"),
    ],
)
def test_missing_any_source_field_is_rejected(
    field_path: tuple[str, ...], store_factory: StoreFactory
) -> None:
    payload = _valid_payload()
    node = payload
    for key in field_path[:-1]:
        node = node[key]
    del node[field_path[-1]]
    store = store_factory()
    with pytest.raises(SourceRejectedError):
        store.add_raw(payload)
    assert store.count() == 0


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("edition", "license"), ""),
        (("edition", "version_title"), ""),
        (("text",), ""),
        (("ref",), "  padded  "),
        (("ref",), "bad\x00ref"),
        (("provenance", "content_sha256"), "not-a-hash"),
        (("provenance", "content_sha256"), "0" * 64),  # well-formed but wrong hash
        (("edition", "language"), "fr"),
    ],
)
def test_empty_or_inconsistent_source_values_are_rejected(
    path: tuple[str, ...], value: str, store_factory: StoreFactory
) -> None:
    payload = _valid_payload()
    node = payload
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(SourceRejectedError):
        store_factory().add_raw(payload)


def test_tampered_text_with_stale_hash_is_rejected(store_factory: StoreFactory) -> None:
    payload = _valid_payload()
    payload["text"] = payload["text"] + " (edited)"
    with pytest.raises(SourceRejectedError):
        store_factory().add_raw(payload)


def test_roundtrip_preserves_language_edition_and_provenance(store: SourceStore) -> None:
    seg = store.get("TestFixture 2:1", "Synthetic Edition")
    assert seg is not None
    assert seg.edition.language == "he"
    assert seg.text == "שלום עולם"
    assert seg.provenance.snapshot == "fixture-v1"
