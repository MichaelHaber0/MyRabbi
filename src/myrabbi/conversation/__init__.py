"""Conversation layer (Phase 2, sections 7, 8, 15): onboarding, clarification, commands.

Everything here is deterministic code. No model writes any text the user sees. Replies are either
``DialogReply`` (system-rendered conversation text, sealed by ``OutboundAuthorizer.dialog``) or
``Reroute`` (re-enter the verified pipeline with a different text, e.g. "show source").
"""

from myrabbi.conversation.consent import ConsentLedger, ConsentRecord
from myrabbi.conversation.handler import ConversationHandler, SessionProfileProvider
from myrabbi.conversation.replies import DialogReply, Reroute
from myrabbi.conversation.responder import ResearchResponder
from myrabbi.conversation.state import Session, SessionStore

__all__ = [
    "ConsentLedger",
    "ConsentRecord",
    "ConversationHandler",
    "DialogReply",
    "Reroute",
    "ResearchResponder",
    "Session",
    "SessionProfileProvider",
    "SessionStore",
]
