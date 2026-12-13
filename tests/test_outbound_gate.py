"""Unverified outbound responses must never be delivered."""

from __future__ import annotations

import pytest

from myrabbi.citations import Citation
from myrabbi.errors import UnverifiedOutboundError
from myrabbi.transport import MockWhatsAppTransport
from myrabbi.validation import (
    AnswerValidator,
    Claim,
    DraftAnswer,
    ModelVerification,
    NoticeKind,
    OutboundMessage,
    Sealer,
)

EDITION = "Synthetic Edition"
GOOD = Citation(ref="TestFixture 1:1", version_title=EDITION, quote="alpha beta")


def draft(*claims: Claim, kind: str = "answer", gen: str = "gen/model-a") -> DraftAnswer:
    return DraftAnswer(kind=kind, generator_id=gen, claims=claims)


def claim(statement: str = "A synthetic statement.", cits: tuple[Citation, ...] = (GOOD,)) -> Claim:
    return Claim(statement=statement, tradition="synthetic-tradition", citations=cits)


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


# ---- validator: what gets sealed ---------------------------------------------


def test_fully_cited_answer_is_approved_and_sealed(
    validator: AnswerValidator, sealer: Sealer, transport: MockWhatsAppTransport
) -> None:
    out = validator.approve(draft(claim()))
    assert out.approved and out.reasons == ()
    assert sealer.is_valid(out.message)
    # context (C05): exact ref + edition + the quote + the disclaimer are all rendered
    text = out.message.text
    assert "TestFixture 1:1" in text and EDITION in text and "alpha beta" in text
    assert "not a rabbi" in text
    transport.send("+15550000001", out.message)
    assert transport.outbox[0].text == text


def test_answer_without_claims_is_not_approved(validator: AnswerValidator) -> None:
    out = validator.approve(draft())
    assert not out.approved and "no-claims" in out.reasons
    assert out.message.kind == "notice"


def test_claim_without_citation_is_not_approved(validator: AnswerValidator) -> None:
    out = validator.approve(draft(claim(cits=())))
    assert not out.approved and "claim-0:no-citation" in out.reasons


def test_one_bad_citation_sinks_the_whole_answer(validator: AnswerValidator) -> None:
    fake = Citation(ref="TestFixture 1:1", version_title=EDITION, quote="invented words")
    out = validator.approve(draft(claim(), claim("Second.", (fake,))))
    assert not out.approved
    assert "claim-1:citation-0:quote-not-found" in out.reasons
    assert "Second." not in out.message.text  # nothing from the draft leaks into the notice


def test_nonexistent_source_is_not_approved(validator: AnswerValidator) -> None:
    ghost = Citation(ref="TestFixture 404:1", version_title=EDITION, quote="x")
    out = validator.approve(draft(claim(cits=(ghost,))))
    assert "claim-0:citation-0:unknown-source" in out.reasons


@pytest.mark.parametrize(
    "statement",
    [
        "I am a rabbi and I rule that this is permitted.",
        "As your rabbi, this is permitted.",
        "I hereby rule that this is forbidden.",
        "This is a binding psak.",
        "Speaking on behalf of the Beit Din, you may proceed.",
        "אני הרב ואני פוסק שמותר",
    ],
)
def test_claims_of_religious_authority_are_blocked(
    validator: AnswerValidator, statement: str
) -> None:
    out = validator.approve(draft(claim(statement)))
    assert not out.approved and "claim-0:authority-claim" in out.reasons


def test_model_abstain_text_is_ignored_in_favour_of_fixed_notice(
    validator: AnswerValidator, sealer: Sealer
) -> None:
    out = validator.approve(draft(kind="abstain"))
    assert out.message == sealer.notice(NoticeKind.ABSTAIN)


def test_missing_tradition_cannot_even_be_drafted() -> None:
    with pytest.raises(ValueError, match="tradition"):
        Claim(statement="x", tradition="", citations=(GOOD,))


# ---- independent verification (C08) ------------------------------------------


def test_self_verification_is_not_accepted(validator: AnswerValidator) -> None:
    out = validator.approve(
        draft(claim(), gen="gen/model-a"),
        [ModelVerification(verifier_id="gen/model-a", approved=True)],
    )
    assert not out.approved and "self-verification-not-accepted" in out.reasons


def test_independent_verifier_can_veto(validator: AnswerValidator) -> None:
    out = validator.approve(
        draft(claim()), [ModelVerification(verifier_id="ver/model-b", approved=False)]
    )
    assert not out.approved and "independent-verifier-rejected" in out.reasons


def test_model_approval_alone_never_overrides_failed_deterministic_checks(
    validator: AnswerValidator,
) -> None:
    out = validator.approve(
        draft(claim(cits=())), [ModelVerification(verifier_id="ver/model-b", approved=True)]
    )
    assert not out.approved


def test_independent_model_requirement_when_enabled(
    verifier_fixture_validator: AnswerValidator,
) -> None:
    v = verifier_fixture_validator
    assert not v.approve(draft(claim())).approved
    ok = v.approve(draft(claim()), [ModelVerification(verifier_id="ver/model-b", approved=True)])
    assert ok.approved


@pytest.fixture
def verifier_fixture_validator(verifier: object, sealer: Sealer) -> AnswerValidator:
    from myrabbi.citations import CitationVerifier

    assert isinstance(verifier, CitationVerifier)
    return AnswerValidator(verifier, sealer, require_independent_model_verifier=True)
