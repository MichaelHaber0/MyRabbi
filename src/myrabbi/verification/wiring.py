"""Trusted bootstrap: enrol the deterministic verifiers and build the verifier+authorizer.

In production the master key comes from a secret (never committed); each verifier key is
derived from it by HMAC so a leak of one derived key does not reveal the master.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from collections.abc import Callable
from dataclasses import dataclass

from myrabbi.reviewed import ReviewedAnswerLibrary, ReviewerDirectory
from myrabbi.validation.outbound import Sealer
from myrabbi.verification.annotations import AnnotationProvider, InMemoryAnnotations
from myrabbi.verification.authorizer import AUTHORIZER_ID, OutboundAuthorizer
from myrabbi.verification.binding import ReplayGuard, SigningHandle, VerifierKind, VerifierRegistry
from myrabbi.verification.evidence import SegmentSource
from myrabbi.verification.layers import CHECKED_LAYERS, Layer
from myrabbi.verification.verifier import (
    APPROVED_LIBRARY_VERIFIER,
    LayeredVerifier,
    verifier_id_for,
)


def derive_key(master: bytes, verifier_id: str) -> bytes:
    return hmac.new(master, b"verifier-key\n" + verifier_id.encode(), hashlib.sha256).digest()


@dataclass
class VerificationStack:
    registry: VerifierRegistry
    verifier: LayeredVerifier
    authorizer: OutboundAuthorizer
    replay: ReplayGuard
    library: ReviewedAnswerLibrary
    reviewers: ReviewerDirectory


def build_stack(
    *,
    master_key: bytes,
    source: SegmentSource,
    sealer: Sealer,
    annotations: AnnotationProvider | None = None,
    replay: ReplayGuard | None = None,
    production: bool = True,
    clock: Callable[[], float] = time.time,
) -> VerificationStack:
    if len(master_key) < 32:
        raise ValueError("verifier master key too short")
    registry = VerifierRegistry()
    handles: dict[Layer, SigningHandle] = {}
    for layer in CHECKED_LAYERS:
        vid = verifier_id_for(layer)
        handles[layer] = registry.enroll(
            vid, VerifierKind.DETERMINISTIC, frozenset({layer}), derive_key(master_key, vid)
        )
    lib_handle = registry.enroll(
        APPROVED_LIBRARY_VERIFIER,
        VerifierKind.DETERMINISTIC,
        frozenset(layer for layer in CHECKED_LAYERS if layer >= Layer.CITATION_RELEVANCE),
        derive_key(master_key, APPROVED_LIBRARY_VERIFIER),
    )
    auth_handle = registry.enroll(
        AUTHORIZER_ID,
        VerifierKind.DETERMINISTIC,
        frozenset({Layer.OUTBOUND_AUTHORIZATION}),
        derive_key(master_key, AUTHORIZER_ID),
    )
    if production and (replay is None or not replay.persistent):
        # Fail closed: an in-memory guard forgets every nonce on restart, so a captured
        # verification report could be replayed after a crash or redeploy.
        raise ValueError("production requires a file-backed replay guard (ReplayGuard(path))")
    reviewers = ReviewerDirectory(production=production)
    library = ReviewedAnswerLibrary(reviewers, production=production)
    guard = replay or ReplayGuard()
    verifier = LayeredVerifier(
        source=source,
        annotations=annotations or InMemoryAnnotations(),
        handles=handles,
        library=library,
        library_handle=lib_handle,
        clock=clock,
    )
    authorizer = OutboundAuthorizer(
        sealer=sealer,
        registry=registry,
        replay_guard=guard,
        source=source,
        library=library,
        handle=auth_handle,
        clock=clock,
    )
    return VerificationStack(registry, verifier, authorizer, guard, library, reviewers)
