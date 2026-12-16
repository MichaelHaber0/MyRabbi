"""Signed webhook verification and the GET verification challenge."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from myrabbi.transport.whatsapp import (
    OperatingMode,
    compute_signature,
    verification_challenge,
    verify_signature,
)
from tests.test_whatsapp_support import (
    APP_SECRET_VALUE,
    VERIFY_TOKEN_VALUE,
    load_fixture,
    make_env,
    signed_headers,
)

SECRET = SecretStr(APP_SECRET_VALUE)
BODY = load_fixture("text_basic.json")


def test_valid_signature_accepted() -> None:
    assert verify_signature(SECRET, BODY, compute_signature(SECRET, BODY))


def test_signature_matches_independent_hmac() -> None:
    want = "sha256=" + hmac.new(APP_SECRET_VALUE.encode(), BODY, hashlib.sha256).hexdigest()
    assert compute_signature(SECRET, BODY) == want


def test_uppercase_hex_digest_is_accepted_as_same_digest() -> None:
    hdr = compute_signature(SECRET, BODY)
    assert verify_signature(SECRET, BODY, "sha256=" + hdr[len("sha256=") :].upper())


@pytest.mark.parametrize(
    "header",
    [
        None,
        "",
        "sha256=",
        "sha256=zz",
        "sha1=" + "0" * 40,
        "0" * 64,
        "sha256=" + "0" * 63,
        "sha256=" + "0" * 65,
        " ",
        12345,
        b"sha256=" + b"0" * 64,
    ],
)
def test_missing_or_malformed_signature_rejected(header: object) -> None:
    assert not verify_signature(SECRET, BODY, header)


def test_wrong_secret_rejected() -> None:
    assert not verify_signature(SECRET, BODY, compute_signature(SecretStr("b" * 32), BODY))


def test_tampered_body_rejected() -> None:
    hdr = compute_signature(SECRET, BODY)
    assert not verify_signature(SECRET, BODY + b" ", hdr)
    assert not verify_signature(SECRET, BODY.replace(b"another", b"anothex"), hdr)


def test_signature_is_over_raw_bytes_not_reserialised_json() -> None:
    # Same JSON value, different bytes (whitespace): the signature must not transfer.
    pretty = json.dumps(json.loads(BODY), indent=4).encode()
    assert not verify_signature(SECRET, pretty, compute_signature(SECRET, BODY))


def test_comparison_is_constant_time() -> None:
    src = Path("src/myrabbi/transport/whatsapp/signature.py").read_text()
    assert "compare_digest" in src
    assert "== " not in src.split("def verify_signature")[1].split("def verification_challenge")[0]


# ---- GET challenge ------------------------------------------------------------------------


def _q(**kw: str) -> dict[str, str]:
    base = {
        "hub.mode": "subscribe",
        "hub.verify_token": VERIFY_TOKEN_VALUE,
        "hub.challenge": "1158201444",
    }
    base.update({k.replace("_", ".", 1): v for k, v in kw.items()})
    return base


def test_challenge_echoed_for_valid_handshake() -> None:
    assert verification_challenge(_q(), SecretStr(VERIFY_TOKEN_VALUE)) == "1158201444"


@pytest.mark.parametrize(
    "mutation",
    [
        {"hub.verify_token": "wrong-token-value"},
        {"hub.verify_token": ""},
        {"hub.mode": "unsubscribe"},
        {"hub.mode": ""},
        {"hub.challenge": "<script>alert(1)</script>"},
        {"hub.challenge": "x" * 129},
        {"hub.challenge": ""},
    ],
)
def test_challenge_rejected_on_bad_input(mutation: dict[str, str]) -> None:
    q = _q()
    q.update(mutation)
    assert verification_challenge(q, SecretStr(VERIFY_TOKEN_VALUE)) is None


@pytest.mark.parametrize("missing", ["hub.mode", "hub.verify_token", "hub.challenge"])
def test_challenge_rejected_when_param_missing(missing: str) -> None:
    q = _q()
    del q[missing]
    assert verification_challenge(q, SecretStr(VERIFY_TOKEN_VALUE)) is None


def test_challenge_rejects_non_string_values() -> None:
    q: dict[str, object] = {"hub.mode": "subscribe", "hub.verify_token": ["a"], "hub.challenge": 5}
    assert verification_challenge(q, SecretStr(VERIFY_TOKEN_VALUE)) is None


# ---- through the gateway -------------------------------------------------------------------


def test_gateway_get_handshake(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    try:
        ok = env.gateway.handle_get(_q())
        assert (ok.status, ok.body, ok.content_type) == (200, "1158201444", "text/plain")
        bad = env.gateway.handle_get(_q(hub_verify_token="nope-nope-nope"))
        assert bad.status == 403 and "1158201444" not in bad.body
    finally:
        env.close()


@pytest.mark.parametrize(
    "mutate",
    ["missing", "malformed", "wrong_secret", "tampered"],
)
def test_gateway_post_rejects_bad_signatures_without_side_effects(
    tmp_path: Path, mutate: str
) -> None:
    env = make_env(tmp_path)
    try:
        headers = signed_headers(BODY)
        body = BODY
        if mutate == "missing":
            headers = {}
        elif mutate == "malformed":
            headers = {"X-Hub-Signature-256": "sha256=nothex"}
        elif mutate == "wrong_secret":
            headers = signed_headers(BODY, "c" * 32)
        else:
            body = BODY.replace(b"another", b"anothex")
        resp = env.gateway.handle_post(headers, body)
        assert resp.status == 403
        assert env.handled == [] and env.api.requests == []
        assert env.deduper.state_of("wamid.FIXTURE_TEXT1") is None
    finally:
        env.close()


def test_gateway_header_name_is_case_insensitive(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    try:
        sig = signed_headers(BODY)["X-Hub-Signature-256"]
        env.open_window()
        resp = env.gateway.handle_post({"x-hub-signature-256": sig}, BODY)
        assert resp.status in (200, 500)  # accepted past the signature gate
        assert resp.status != 403
    finally:
        env.close()


def test_replayed_signed_body_is_authentic_but_deduplicated(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.clock.t = 1749416383.0 + 5
    try:
        first = env.post(BODY)
        second = env.post(BODY)  # byte-identical replay: valid signature, same message id
        assert first.status == second.status == 200
        assert len(env.handled) == 1
        assert env.gateway.last_summary.duplicates == 1
    finally:
        env.close()


def test_modes_exist() -> None:
    assert {m.value for m in OperatingMode} == {"test-sandbox", "free-tier-production"}
