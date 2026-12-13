"""Layered religious-accuracy verification (Phase 1). See docs/VERIFICATION.md."""

from myrabbi.verification.annotations import (
    AnnotationProvider,
    EvidenceRole,
    InMemoryAnnotations,
    SegmentAnnotation,
)
from myrabbi.verification.approved import (
    ApprovedAnswer,
    ApprovedAnswerError,
    ApprovedAnswerLibrary,
    PinnedEvidence,
)
from myrabbi.verification.authorizer import (
    AUTHORIZER_ID,
    OutboundAuthorizer,
    ReleaseDecision,
    ReleaseLevel,
)
from myrabbi.verification.binding import (
    ReplayGuard,
    SignedVerdict,
    SigningHandle,
    VerificationBinding,
    VerificationBindingError,
    VerifierKind,
    VerifierRegistry,
)
from myrabbi.verification.context import (
    NO_PROFILE,
    ProfileSnapshot,
    VerificationRequest,
    VersionPins,
)
from myrabbi.verification.layers import (
    CHECKED_LAYERS,
    NA_RULES,
    Layer,
    LayerVerdict,
    Status,
)
from myrabbi.verification.verifier import (
    APPROVED_LIBRARY_VERIFIER,
    LayeredVerifier,
    VerificationReport,
    verifier_id_for,
)

__all__ = [
    "APPROVED_LIBRARY_VERIFIER",
    "AUTHORIZER_ID",
    "CHECKED_LAYERS",
    "NA_RULES",
    "NO_PROFILE",
    "AnnotationProvider",
    "ApprovedAnswer",
    "ApprovedAnswerError",
    "ApprovedAnswerLibrary",
    "EvidenceRole",
    "InMemoryAnnotations",
    "Layer",
    "LayerVerdict",
    "LayeredVerifier",
    "OutboundAuthorizer",
    "PinnedEvidence",
    "ProfileSnapshot",
    "ReleaseDecision",
    "ReleaseLevel",
    "ReplayGuard",
    "SegmentAnnotation",
    "SignedVerdict",
    "SigningHandle",
    "Status",
    "VerificationBinding",
    "VerificationBindingError",
    "VerificationReport",
    "VerificationRequest",
    "VerifierKind",
    "VerifierRegistry",
    "VersionPins",
    "verifier_id_for",
]
