"""Transport interface. ``send`` is a template method: the seal check cannot be skipped
by a subclass because subclasses only implement ``_deliver``.

Recipient binding (B-028 item 1): a message sealed for one user (``OutboundMessage.recipient``)
is refused when sent to anyone else. The check needs the pseudonymous id of the raw recipient, so
a transport that may carry bound messages is constructed with the ``UserIdHasher``; a bound
message on a transport without one is refused (fail closed).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.errors import FailClosedError, UnverifiedOutboundError
from myrabbi.privacy.ids import UserIdHasher
from myrabbi.validation.outbound import OutboundMessage, SealVerifier


class InboundMessage(BaseModel):
    """One inbound text. ``sender_id`` (a raw phone number) and ``text`` are PRIVATE: they are
    excluded from ``repr``, ``str``, ``model_dump`` and ``model_dump_json``, and validation errors
    do not echo input values (B-028 item 5). Read them through the attributes."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    provider_message_id: str = Field(min_length=1, max_length=256)  # unique per provider
    sender_id: str = Field(min_length=1, max_length=64, repr=False, exclude=True)  # raw number
    text: str = Field(max_length=8000, repr=False, exclude=True)
    received_at: datetime


class WhatsAppTransport(ABC):
    def __init__(
        self,
        sealer: SealVerifier,
        *,
        hasher: UserIdHasher | None = None,
        require_bound_answers: bool = False,
    ) -> None:
        self._sealer = sealer
        self._recipient_hasher = hasher
        self._require_bound_answers = require_bound_answers

    def send(self, recipient_id: str, message: OutboundMessage) -> None:
        if not self._sealer.is_valid(message):
            raise UnverifiedOutboundError("refusing to send: message is not validator-sealed")
        self._check_recipient(recipient_id, message)
        self._deliver(recipient_id, message.text)

    def _check_recipient(self, recipient_id: str, message: OutboundMessage) -> None:
        """Refuse a message that is bound to somebody other than ``recipient_id``."""
        if not message.recipient and not (self._require_bound_answers and message.kind == "answer"):
            return  # fixed, user-independent text
        if self._recipient_hasher is None:
            raise UnverifiedOutboundError("refusing to send: cannot check the recipient binding")
        try:
            user_id = self._recipient_hasher.context_for(recipient_id).user_id
        except FailClosedError as exc:
            raise UnverifiedOutboundError("refusing to send: unrecognisable recipient") from exc
        if not self._sealer.is_valid_for(
            message, recipient=user_id, require_bound_answer=self._require_bound_answers
        ):
            raise UnverifiedOutboundError("refusing to send: message was sealed for another user")

    @abstractmethod
    def _deliver(self, recipient_id: str, text: str) -> None: ...
