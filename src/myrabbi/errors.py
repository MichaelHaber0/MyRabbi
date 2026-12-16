"""Error taxonomy.

Every error derived from :class:`FailClosedError` means "a critical validation failed;
the system must NOT proceed, must NOT send the content, and must abstain or stop".
Callers must never catch these and continue as if the check passed.
"""

from __future__ import annotations


class MyRabbiError(Exception):
    """Base class for all MyRabbi errors."""


class FailClosedError(MyRabbiError):
    """A critical check failed. The only safe continuation is to abstain/stop."""


class ConfigError(FailClosedError):
    """Required configuration is missing or invalid."""


class ConstitutionIntegrityError(FailClosedError):
    """The constitution file is missing, malformed, or does not match its pinned hash."""


class ConstitutionalOverrideError(FailClosedError):
    """Something attempted to alter or bypass the constitution at runtime."""


class SourceRejectedError(FailClosedError):
    """A source record was refused (missing provenance/edition or disallowed license)."""


class CitationError(FailClosedError):
    """A citation could not be verified against stored source text."""


class UnverifiedOutboundError(FailClosedError):
    """Something tried to send content that did not pass the outbound validator.

    ``nothing_sent`` is the transport-neutral marker the pipeline reads (B-028 item 6): True only
    when the error proves that no byte reached the provider, so the inbound message may be
    recorded as a retry-safe failure instead of an ambiguous send."""

    nothing_sent = True


class PaidProviderBlockedError(FailClosedError):
    """A paid, unknown or unverified-free inference provider was requested."""


class BudgetExceededError(FailClosedError):
    """Any non-zero spend was attempted or recorded. The budget is $0."""


class NoFreeProviderAvailableError(FailClosedError):
    """No verified-free provider can serve the request; the system must abstain."""


class CrossUserAccessError(FailClosedError):
    """A user context tried to read or write another user's data."""


class AuditIntegrityError(FailClosedError):
    """The audit log is unwritable or its hash chain does not verify."""
