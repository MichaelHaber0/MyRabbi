"""Transport interface. ``send`` is a template method: the seal check cannot be skipped
by a subclass because subclasses only implement ``_deliver``."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.errors import UnverifiedOutboundError
from myrabbi.validation.outbound import OutboundMessage, SealVerifier


class InboundMessage(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider_message_id: str = Field(min_length=1, max_length=256)  # unique per provider
    sender_id: str = Field(min_length=1, max_length=64)  # raw number: in-memory only
    text: str = Field(max_length=8000)
    received_at: datetime


class WhatsAppTransport(ABC):
    def __init__(self, sealer: SealVerifier) -> None:
        self._sealer = sealer

    def send(self, recipient_id: str, message: OutboundMessage) -> None:
        if not self._sealer.is_valid(message):
            raise UnverifiedOutboundError("refusing to send: message is not validator-sealed")
        self._deliver(recipient_id, message.text)

    @abstractmethod
    def _deliver(self, recipient_id: str, text: str) -> None: ...
