"""Unverified outbound responses must never be delivered."""

from __future__ import annotations

import pytest

from myrabbi.errors import UnverifiedOutboundError
from myrabbi.transport import MockWhatsAppTransport
from myrabbi.validation import Claim, NoticeKind, OutboundMessage, Sealer

# ---- transport refuses anything that is not sealed ---------------------------


def test_raw_string_cannot_be_sent(transport: MockWhatsAppTransport) -> None:
    with pytest.raises(UnverifiedOutboundError):
        transport.send("+15550000001", "The halacha is X.")  # type: ignore[arg-type]
    assert transport.outbox == []


def test_hand_forged_message_cannot_be_sent(transport: MockWhatsAppTransport) -> None:
    forged = OutboundMessage(kind="answer", text="Unverified ruling", seal="0" * 64)
    with pytest.raises(UnverifiedOutboundError):
        transport.send("+15550000001", forged)
    assert transport.outbox == []


def test_message_sealed_by_a_different_sealer_is_rejected(
    transport: MockWhatsAppTransport,
) -> None:
    foreign = Sealer().seal_answer("text from another process/key")
    with pytest.raises(UnverifiedOutboundError):
        transport.send("+15550000001", foreign)
    assert transport.outbox == []


def test_tampering_after_sealing_is_detected(
    sealer: Sealer, transport: MockWhatsAppTransport
) -> None:
    sealed = sealer.seal_answer("original verified text")
    tampered = OutboundMessage(sealed.kind, "edited after validation", sealed.seal)
    with pytest.raises(UnverifiedOutboundError):
        transport.send("+15550000001", tampered)
    # kind swap (answer seal reused as notice) also fails
    swapped = OutboundMessage("notice", sealed.text, sealed.seal)
    with pytest.raises(UnverifiedOutboundError):
        transport.send("+15550000001", swapped)
    assert transport.outbox == []


def test_sealed_message_is_delivered(sealer: Sealer, transport: MockWhatsAppTransport) -> None:
    transport.send("+15550000001", sealer.notice(NoticeKind.ABSTAIN))
    assert len(transport.outbox) == 1


def test_missing_tradition_cannot_even_be_drafted() -> None:
    with pytest.raises(ValueError, match="tradition"):
        Claim(statement="x", tradition="")


# Approval semantics (what may be sealed, and why) are tested in tests/test_verification.py.
# Phase 0's "fully cited answer is approved" test was removed on purpose: the architect's
# Phase 1 correction established that quotation existence is NOT answer verification.
