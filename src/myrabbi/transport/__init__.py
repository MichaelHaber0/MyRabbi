"""WhatsApp transport abstraction and mock."""

from myrabbi.transport.base import InboundMessage, WhatsAppTransport
from myrabbi.transport.dedupe import InboundDeduper
from myrabbi.transport.mock import MockWhatsAppTransport

__all__ = ["InboundDeduper", "InboundMessage", "MockWhatsAppTransport", "WhatsAppTransport"]
