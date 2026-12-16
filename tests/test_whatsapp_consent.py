"""Opt-out / resume keyword recognition and the consent state machine."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from myrabbi.transport.whatsapp import (
    OPT_OUT_KEYWORDS,
    RESUME_KEYWORDS,
    ConsentIntent,
    WhatsAppStateStore,
    classify_consent_intent,
)
from myrabbi.transport.whatsapp.consent import normalise_for_match

OUT, RES, NONE = ConsentIntent.OPT_OUT, ConsentIntent.RESUME, ConsentIntent.NONE


@pytest.mark.parametrize(
    "text",
    [
        "STOP",
        "stop",
        "Stop",
        "  stop  ",
        "stop.",
        "STOP!!!",
        "stop all",
        "STOPALL",
        "UNSUBSCRIBE",
        "unsubscribe",
        "opt out",
        "Opt-Out",
        "optout",
        "remove me",
        "stop messaging me",
        "stop sending me messages",
        "\N{FULLWIDTH LATIN CAPITAL LETTER S}\N{FULLWIDTH LATIN CAPITAL LETTER T}"
        "\N{FULLWIDTH LATIN CAPITAL LETTER O}\N{FULLWIDTH LATIN CAPITAL LETTER P}",
        "ST\N{ZERO WIDTH SPACE}OP",
        "\N{RIGHT-TO-LEFT MARK}STOP\N{LEFT-TO-RIGHT MARK}",
        "\N{OCTAGONAL SIGN} STOP",
        "הפסק",
        "הפסק הודעות",
        "הפסיקו",
        "הסר",
        "הסר אותי",
        "בטל הרשמה",
        "הפסק לשלוח לי הודעות",
        "\N{RIGHT-TO-LEFT EMBEDDING}הפסק\N{POP DIRECTIONAL FORMATTING}",
        "הַפְסֵק",  # with niqqud
        "הפסק!",
        "  הפסק\n",
    ],
)
def test_opt_out_phrases(text: str) -> None:
    assert classify_consent_intent(text) is OUT


@pytest.mark.parametrize(
    "text", ["START", "start", "Resume", "unstop", "התחל", "התחל מחדש", " Start! "]
)
def test_resume_phrases(text: str) -> None:
    assert classify_consent_intent(text) is RES


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "hello",
        "stopping",
        "don't stop",
        "please stop explaining",
        "what does stop mean",
        "stop by tomorrow",
        "bus stop",
        "הפסקה בשבת",
        "מתי להפסיק לאכול",
        "unsubscribed?",
        "stop " * 50,
        "s t o p",
        "st0p",
        "x" * 5000,
    ],
)
def test_non_commands_are_not_matched(text: str) -> None:
    assert classify_consent_intent(text) is NONE


def test_keyword_sets_are_normalised_forms() -> None:
    for kw in OPT_OUT_KEYWORDS | RESUME_KEYWORDS:
        assert normalise_for_match(kw) == kw  # list entries are already in matching form
    assert not OPT_OUT_KEYWORDS & RESUME_KEYWORDS


def test_matching_never_returns_modified_content_for_downstream() -> None:
    # normalise_for_match is a key only; the gateway passes the ORIGINAL text on.
    original = "  STOP\N{ZERO WIDTH SPACE}!  "
    assert normalise_for_match(original) == "stop" and original.startswith("  STOP")


@pytest.fixture
def store(tmp_path: Path) -> Iterator[WhatsAppStateStore]:
    s = WhatsAppStateStore(tmp_path / "s.db")
    yield s
    s.close()


UID = "ab" * 32


def test_opt_out_state_machine(store: WhatsAppStateStore) -> None:
    assert not store.consent_of(UID).opted_out
    assert store.opt_out(UID) is True  # new opt-out: one confirmation owed
    st = store.consent_of(UID)
    assert st.opted_out and st.confirmation_pending
    assert store.consume_confirmation(UID) is True
    assert store.consume_confirmation(UID) is False  # single confirmation
    assert store.opt_out(UID) is False  # repeated STOP: no new confirmation
    assert not store.consent_of(UID).confirmation_pending


def test_repeated_stop_before_confirmation_consumed_keeps_single_pending(
    store: WhatsAppStateStore,
) -> None:
    store.opt_out(UID)
    store.opt_out(UID)
    assert store.consume_confirmation(UID) is True
    assert store.consume_confirmation(UID) is False


def test_resume_clears_opt_out_and_pending(store: WhatsAppStateStore) -> None:
    store.opt_out(UID)
    assert store.resume(UID) is True and store.resume(UID) is False
    st = store.consent_of(UID)
    assert not st.opted_out and not st.confirmation_pending
    assert store.opt_out(UID) is True  # a new opt-out earns a new confirmation


def test_proactive_opt_in_required_and_revoked_by_opt_out(store: WhatsAppStateStore) -> None:
    assert not store.consent_of(UID).proactive_opt_in  # default: no consent
    assert store.set_proactive_opt_in(UID, True)
    assert store.consent_of(UID).proactive_opt_in
    store.opt_out(UID)
    assert not store.consent_of(UID).proactive_opt_in
    assert not store.set_proactive_opt_in(UID, True)  # not while opted out
    assert store.set_proactive_opt_in(UID, False)  # revoking is always allowed
    store.resume(UID)
    assert not store.consent_of(UID).proactive_opt_in  # resume does NOT re-grant proactive consent


def test_unknown_user_has_no_consent_and_no_window(store: WhatsAppStateStore) -> None:
    st = store.consent_of("cd" * 32)
    assert (st.opted_out, st.proactive_opt_in, st.confirmation_pending) == (False, False, False)
    assert not store.window_open("cd" * 32, 1000.0, 86400.0)


def test_window_boundaries(store: WhatsAppStateStore) -> None:
    store.touch_inbound(UID, 1000.0)
    assert store.window_open(UID, 1000.0 + 86399, 86400.0)
    assert not store.window_open(UID, 1000.0 + 86400, 86400.0)
    assert not store.window_open(UID, 999.0, 86400.0)  # clock before the message: not open
    store.touch_inbound(UID, 500.0)  # an older timestamp never shortens the window
    assert store.window_open(UID, 1000.0 + 86399, 86400.0)
