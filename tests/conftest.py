"""Shared fixtures.

All source text below is SYNTHETIC test data (ref names start with "TestFixture").
It is deliberately not real religious text, so a test can never be mistaken for a source.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr

from myrabbi.audit import AuditLog
from myrabbi.citations import CitationVerifier
from myrabbi.privacy import UserIdHasher
from myrabbi.sources import Edition, LicensePolicy, Provenance, SourceSegment, SourceStore
from myrabbi.sources.models import sha256_text
from myrabbi.transport import InboundDeduper, MockWhatsAppTransport
from myrabbi.validation import Sealer
from myrabbi.verification import InMemoryAnnotations, VersionPins
from myrabbi.verification.wiring import VerificationStack, build_stack

PEPPER = SecretStr("p" * 40)
SENDER_A = "+15550000001"
SENDER_B = "+15550000002"

SegmentFactory = Callable[..., SourceSegment]


def make_segment(
    ref: str = "TestFixture 1:1",
    text: str = "synthetic alpha beta gamma",
    license: str = "CC0",
    version_title: str = "Synthetic Edition",
    language: str = "en",
) -> SourceSegment:
    return SourceSegment(
        ref=ref,
        work="TestFixture",
        text=text,
        edition=Edition(
            provider="test",
            version_title=version_title,
            version_source="synthetic://fixture",
            license=license,
            language=language,
        ),
        provenance=Provenance(
            fetched_at=datetime(2026, 1, 1, tzinfo=UTC),
            url="https://example.invalid/fixture",
            snapshot="fixture-v1",
            content_sha256=sha256_text(text),
        ),
    )


@pytest.fixture
def segment_factory() -> SegmentFactory:
    return make_segment


StoreFactory = Callable[..., SourceStore]


@pytest.fixture
def store_factory() -> Iterator[StoreFactory]:
    """Creates SourceStores that are always closed (warnings are errors in this suite)."""
    created: list[SourceStore] = []

    def _make(policy: LicensePolicy | None = None) -> SourceStore:
        s = SourceStore(policy=policy)
        created.append(s)
        return s

    yield _make
    for s in created:
        s.close()


@pytest.fixture
def store() -> Iterator[SourceStore]:
    s = SourceStore()
    s.add(make_segment())
    s.add(make_segment(ref="TestFixture 1:2", text="<b>delta</b>   epsilon\nzeta"))
    s.add(make_segment(ref="TestFixture 2:1", text="שלום עולם", language="he"))
    yield s
    s.close()


@pytest.fixture
def verifier(store: SourceStore) -> CitationVerifier:
    return CitationVerifier(store)


@pytest.fixture
def sealer() -> Sealer:
    return Sealer()


PINS = VersionPins(
    corpus_version="corpus-test-1",
    constitution_version="constitution-test-1",
    authority_policy_version="authority-policy-test-1",
)
MASTER_KEY = b"m" * 32


@pytest.fixture
def annotation_store() -> InMemoryAnnotations:
    return InMemoryAnnotations()


@pytest.fixture
def stack(
    store: SourceStore, sealer: Sealer, annotation_store: InMemoryAnnotations
) -> Iterator[VerificationStack]:
    s = build_stack(
        master_key=MASTER_KEY,
        source=store,
        sealer=sealer,
        annotations=annotation_store,
        production=False,
    )
    yield s
    s.replay.close()


@pytest.fixture
def audit(tmp_path: Path) -> AuditLog:
    return AuditLog(tmp_path / "audit.jsonl")


@pytest.fixture
def hasher() -> UserIdHasher:
    return UserIdHasher(PEPPER)


@pytest.fixture
def transport(sealer: Sealer, hasher: UserIdHasher) -> MockWhatsAppTransport:
    return MockWhatsAppTransport(sealer.verifier(), hasher=hasher)


@pytest.fixture
def deduper() -> Iterator[InboundDeduper]:
    d = InboundDeduper()
    yield d
    d.close()
