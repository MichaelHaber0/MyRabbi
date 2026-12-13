from __future__ import annotations

from dataclasses import dataclass

from myrabbi.citations import Citation


@dataclass(frozen=True, slots=True)
class DialogReply:
    text: str
    quotes: tuple[Citation, ...] = ()  # verified at seal time; no other quotation is allowed


@dataclass(frozen=True, slots=True)
class Reroute:
    """Process ``text`` through the classifier/verifier/authorizer instead of replying directly."""

    text: str
