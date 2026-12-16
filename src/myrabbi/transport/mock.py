"""In-memory mock WhatsApp transport for development and tests. Sends nothing anywhere."""

from __future__ import annotations

from dataclasses import dataclass

from myrabbi.privacy.ids import UserIdHasher
from myrabbi.transport.base import WhatsAppTransport
from myrabbi.validation.outbound import SealVerifier


@dataclass(frozen=True, slots=True)
class DeliveredMessage:
    recipient_id: str
    text: str


class MockWhatsAppTransport(WhatsAppTransport):
    def __init__(
        self,
        sealer: SealVerifier,
        *,
        hasher: UserIdHasher | None = None,
        require_bound_answers: bool = False,
    ) -> None:
        super().__init__(sealer, hasher=hasher, require_bound_answers=require_bound_answers)
        self.outbox: list[DeliveredMessage] = []

    def _deliver(self, recipient_id: str, text: str) -> None:
        self.outbox.append(DeliveredMessage(recipient_id, text))
