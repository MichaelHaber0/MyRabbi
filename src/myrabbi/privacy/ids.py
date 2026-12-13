"""Pseudonymous user ids.

The raw WhatsApp number is HMAC'd with a secret pepper immediately on receipt; the raw
number is never persisted or logged by MyRabbi code. (The transport provider still sees
it - see SECURITY.md for the residual-risk discussion.)
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass

from pydantic import SecretStr

from myrabbi.errors import FailClosedError

_E164_LIKE = re.compile(r"^\+?[0-9]{6,20}$")


@dataclass(frozen=True, slots=True)
class UserContext:
    """Capability naming the *only* user whose data a code path may touch."""

    user_id: str

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9a-f]{64}", self.user_id):
            raise FailClosedError("UserContext requires a 64-hex pseudonymous user id")


class UserIdHasher:
    def __init__(self, pepper: SecretStr) -> None:
        self._pepper = pepper.get_secret_value().encode()

    def context_for(self, raw_sender_id: str) -> UserContext:
        normalized = raw_sender_id.strip().replace(" ", "").replace("-", "")
        if not _E164_LIKE.fullmatch(normalized):
            raise FailClosedError("sender id is not a recognizable phone-number-like id")
        digest = hmac.new(self._pepper, normalized.lstrip("+").encode(), hashlib.sha256)
        return UserContext(user_id=digest.hexdigest())
