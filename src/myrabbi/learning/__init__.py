"""Offline learning experiences (Phase 3, section 7): Chumash, Mishnah, Gemara structure, Halacha
navigation and chavruta questions.

Everything shown to a user is a verbatim, licence-permitted source segment with attribution, a
fixed-template navigation prompt, a commentary pointer, or a glossary entry labelled "engineering
glossary, not rabbi reviewed". Explanations are ``InternalDraft`` objects that can only go to the
review pathway. See docs/LEARNING_EXPERIENCES.md.
"""

from myrabbi.learning.drafts import (
    DraftExplainer,
    InMemoryReviewQueue,
    InternalDraft,
    ReviewSink,
    require_sendable,
)
from myrabbi.learning.glossary import Glossary, GlossaryGroup
from myrabbi.learning.library_port import LibrarySourcePort
from myrabbi.learning.models import (
    GLOSSARY_LABEL,
    EditionLabel,
    GlossaryItem,
    LearningError,
    LearningOutput,
    PointerItem,
    PromptItem,
    QuestionItem,
    QuestionKind,
    QuoteItem,
    Track,
)
from myrabbi.learning.port import CommentaryRef, EditionInfo, Neighbours, SourcePort
from myrabbi.learning.render import render_plain
from myrabbi.learning.session import (
    Command,
    InMemorySessionStore,
    LearningConfig,
    LearningEngine,
    ParsedCommand,
    ReadingPlan,
    SessionState,
    StepResult,
    parse_command,
)

__all__ = [
    "GLOSSARY_LABEL",
    "Command",
    "CommentaryRef",
    "DraftExplainer",
    "EditionInfo",
    "EditionLabel",
    "Glossary",
    "GlossaryGroup",
    "GlossaryItem",
    "InMemoryReviewQueue",
    "InMemorySessionStore",
    "InternalDraft",
    "LearningConfig",
    "LearningEngine",
    "LearningError",
    "LearningOutput",
    "LibrarySourcePort",
    "Neighbours",
    "ParsedCommand",
    "PointerItem",
    "PromptItem",
    "QuestionItem",
    "QuestionKind",
    "QuoteItem",
    "ReadingPlan",
    "ReviewSink",
    "SessionState",
    "SourcePort",
    "StepResult",
    "Track",
    "parse_command",
    "render_plain",
    "require_sendable",
]
