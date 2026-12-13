"""Advanced halachic research engine (Phase 2, sections 5 and 9).

Produces an evidence DOSSIER, never a ruling. Practical guidance is not produced here: the only
route to it is a signed reviewed answer (see ``myrabbi.reviewed``).
"""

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
from myrabbi.research.roles import RoleBook, role_signing_payload

__all__ = [
    "PIPELINE_STEPS",
    "Dossier",
    "DossierPassage",
    "EngineConcern",
    "Mode",
    "PassageRole",
    "ReleaseCategory",
    "ResearchEngine",
    "RoleBook",
    "StepRecord",
    "StepStatus",
    "role_signing_payload",
    "select_mode",
]
