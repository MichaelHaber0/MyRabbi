"""Webhook authenticity: ``X-Hub-Signature-256`` and the GET verification challenge.

Behaviour modelled on Meta's public "Create a webhook endpoint" page (read 2026-12-16,
https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/create-webhook-endpoint):
HMAC-SHA256 over the RAW request body keyed by the app secret, compared with the hex digest
after ``sha256=``. Verification happens BEFORE any parsing of the body.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Mapping

from pydantic import SecretStr

_HEADER = re.compile(r"sha256=([0-9a-fA-F]{64})")
_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{1,128}")


def compute_signature(app_secret: SecretStr, raw_body: bytes) -> str:
    """Return the full header value (``sha256=<hex>``) for ``raw_body``."""
    mac = hmac.new(app_secret.get_secret_value().encode(), raw_body, hashlib.sha256)
    return "sha256=" + mac.hexdigest()


def verify_signature(app_secret: SecretStr, raw_body: bytes, header: object) -> bool:
    """Constant-time check. Missing, non-string, malformed or wrong signatures return False."""
    if not isinstance(header, str):
        return False
    m = _HEADER.fullmatch(header.strip())
    if m is None:
        return False
    expected = compute_signature(app_secret, raw_body)[len("sha256=") :]
    return hmac.compare_digest(expected.encode(), m.group(1).lower().encode())


def verification_challenge(query: Mapping[str, object], verify_token: SecretStr) -> str | None:
    """GET handshake. Returns the challenge to echo (HTTP 200, text/plain) or ``None`` (reject).

    The challenge is only echoed if it is a short ``[A-Za-z0-9_-]`` token, so the endpoint can
    never be used to reflect attacker-controlled markup.
    """
    mode, token = query.get("hub.mode"), query.get("hub.verify_token")
    challenge = query.get("hub.challenge")
    if not (isinstance(mode, str) and isinstance(token, str) and isinstance(challenge, str)):
        return None
    ok_token = hmac.compare_digest(
        token.encode(), verify_token.get_secret_value().encode()
    )  # compare before mode so timing does not depend on it
    if mode != "subscribe" or not ok_token:
        return None
    return challenge if _CHALLENGE.fullmatch(challenge) else None
