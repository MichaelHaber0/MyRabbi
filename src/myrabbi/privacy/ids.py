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
_SEPARATORS = " -."
_PAREN_GROUP = re.compile(r"\(([0-9]+)\)")


def normalise_phone(raw: str) -> str:
    """Canonical digit string of a phone-number-like id, or raise :class:`FailClosedError`.

    Accepted spellings of ONE number hash identically (B-028 item 10): ``+15550000001``,
    ``15550000001``, ``+1 555-000-0001``, ``+1.555.000.0001`` and ``+1 (555) 000-0001``.
    Separators are space, hyphen and dot. Anything ambiguous is refused: a ``+`` anywhere but the
    first character, unbalanced / nested / empty / repeated parentheses, a parenthesised group
    that is not digits only, the trunk-prefix form ``+44 (0) 20 ...`` (whether the 0 is dialled
    is exactly the ambiguity), a leading or trailing separator, and any other character.
    """
    s = raw.strip()
    if not s or len(s) > 40:
        raise FailClosedError("sender id is not a recognizable phone-number-like id")
    body = s[1:] if s.startswith("+") else s
    if "+" in body:
        raise FailClosedError("sender id is not a recognizable phone-number-like id")
    groups = _PAREN_GROUP.findall(body)
    if body.count("(") != len(groups) or body.count(")") != len(groups) or len(groups) > 1:
        raise FailClosedError("sender id is not a recognizable phone-number-like id")
    if groups and (s.startswith("+") and groups[0].startswith("0")):
        raise FailClosedError("sender id has an ambiguous trunk prefix")
    flat = _PAREN_GROUP.sub(lambda m: m.group(1), body)
    if not flat or flat[0] in _SEPARATORS or flat[-1] in _SEPARATORS:
        raise FailClosedError("sender id is not a recognizable phone-number-like id")
    digits = "".join(ch for ch in flat if ch not in _SEPARATORS)
    if not _E164_LIKE.fullmatch(digits):
        raise FailClosedError("sender id is not a recognizable phone-number-like id")
    return digits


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
        digest = hmac.new(self._pepper, normalise_phone(raw_sender_id).encode(), hashlib.sha256)
        return UserContext(user_id=digest.hexdigest())
