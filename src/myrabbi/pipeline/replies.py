from __future__ import annotations

from dataclasses import dataclass

from myrabbi.validation.dialog import DialogReply


@dataclass(frozen=True, slots=True)
class Reroute:
    """Process ``text`` through the classifier/verifier/authorizer instead of replying directly."""

    text: str


__all__ = ["DialogReply", "Reroute"]
