"""Advanced halachic research engine (Phase 2, sections 5 and 9).

Produces an evidence DOSSIER, never a ruling. Practical guidance is not produced here: the only
route to it is a signed reviewed answer (see ``myrabbi.reviewed``).
"""

from myrabbi.research.agent import AgentConfig, ModelSet, ResearchAgent
from myrabbi.research.budget import BudgetMeter, BudgetUsage, Limit, ResearchBudget
from myrabbi.research.dossier_v2 import AGENT_STEPS, ResearchDossierV2, StopReason
from myrabbi.research.engine import ResearchEngine
from myrabbi.research.model import (
    PIPELINE_STEPS,
    Dossier,
    DossierPassage,
    EngineConcern,
    Mode,
    PassageRole,
    ReleaseCategory,
    StepRecord,
    StepStatus,
    select_mode,
)
from myrabbi.research.model_roles import (
    FakeModel,
    ModelAgreementIsNotCorrectness,
    NonLocalModelError,
)
from myrabbi.research.render import dialog_replies, render_text
from myrabbi.research.roles import RoleBook, role_signing_payload

__all__ = [
    "AGENT_STEPS",
    "PIPELINE_STEPS",
    "AgentConfig",
    "BudgetMeter",
    "BudgetUsage",
    "Dossier",
    "DossierPassage",
    "EngineConcern",
    "FakeModel",
    "Limit",
    "Mode",
    "ModelAgreementIsNotCorrectness",
    "ModelSet",
    "NonLocalModelError",
    "PassageRole",
    "ReleaseCategory",
    "ResearchAgent",
    "ResearchBudget",
    "ResearchDossierV2",
    "ResearchEngine",
    "RoleBook",
    "StepRecord",
    "StepStatus",
    "StopReason",
    "dialog_replies",
    "render_text",
    "role_signing_payload",
    "select_mode",
]
