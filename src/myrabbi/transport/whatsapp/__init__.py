"""WhatsApp Business Cloud API adapter (local, synthetic-fixture tested; NOT live-verified).

See docs/WHATSAPP_ADAPTER.md. Nothing in this package opens a network connection.
"""

from myrabbi.transport.whatsapp.config import OperatingMode, WhatsAppConfig
from myrabbi.transport.whatsapp.consent import (
    OPT_OUT_KEYWORDS,
    RESUME_KEYWORDS,
    ConsentIntent,
    classify_consent_intent,
)
from myrabbi.transport.whatsapp.cost import MessageCategory, WhatsAppCostGuard
from myrabbi.transport.whatsapp.dedupe import ErasableDeduper
from myrabbi.transport.whatsapp.errors import (
    CostRefusedError,
    HttpClientNotConfiguredError,
    HttpTimeoutError,
    HttpTransportError,
    OutboundIdReuseError,
    SendNotCompletedError,
    UnsplittableMessageError,
    WebhookRejectedError,
)
from myrabbi.transport.whatsapp.gateway import (
    ErasureReport,
    WebhookResponse,
    WebhookSummary,
    WhatsAppGateway,
)
from myrabbi.transport.whatsapp.http import HttpClient, HttpRequest, HttpResponse, NullHttpClient
from myrabbi.transport.whatsapp.payload import (
    ParsedWebhook,
    ReceiptStatus,
    StatusEvent,
    UnsupportedInbound,
    UnsupportedKind,
    parse_webhook,
)
from myrabbi.transport.whatsapp.ratelimit import ErasableRateLimiter, InMemoryErasableRateLimiter
from myrabbi.transport.whatsapp.safe_replies import SafeReplies
from myrabbi.transport.whatsapp.signature import (
    compute_signature,
    verification_challenge,
    verify_signature,
)
from myrabbi.transport.whatsapp.splitter import TextPart, split_sealed_text
from myrabbi.transport.whatsapp.state import PartState, WhatsAppStateStore
from myrabbi.transport.whatsapp.transport import (
    SendIntent,
    SendReport,
    SendStatus,
    WhatsAppCloudTransport,
    derive_outbound_id,
)

__all__ = [
    "OPT_OUT_KEYWORDS",
    "RESUME_KEYWORDS",
    "ConsentIntent",
    "CostRefusedError",
    "ErasableDeduper",
    "ErasableRateLimiter",
    "ErasureReport",
    "HttpClient",
    "HttpClientNotConfiguredError",
    "HttpRequest",
    "HttpResponse",
    "HttpTimeoutError",
    "HttpTransportError",
    "InMemoryErasableRateLimiter",
    "MessageCategory",
    "NullHttpClient",
    "OperatingMode",
    "OutboundIdReuseError",
    "ParsedWebhook",
    "PartState",
    "ReceiptStatus",
    "SafeReplies",
    "SendIntent",
    "SendNotCompletedError",
    "SendReport",
    "SendStatus",
    "StatusEvent",
    "TextPart",
    "UnsplittableMessageError",
    "UnsupportedInbound",
    "UnsupportedKind",
    "WebhookRejectedError",
    "WebhookResponse",
    "WebhookSummary",
    "WhatsAppCloudTransport",
    "WhatsAppConfig",
    "WhatsAppCostGuard",
    "WhatsAppGateway",
    "WhatsAppStateStore",
    "classify_consent_intent",
    "compute_signature",
    "derive_outbound_id",
    "parse_webhook",
    "split_sealed_text",
    "verification_challenge",
    "verify_signature",
]
