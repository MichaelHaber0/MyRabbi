"""Rendering of a ``ResearchDossierV2`` by CODE, from records, through existing templates.

* ``render_text`` is the existing :func:`~myrabbi.research.engine.render_dossier` applied to the
  dossier's Dossier view: quotations are the stored text verbatim, labelled "NOT GUIDANCE", and
  only a ``RESEARCH_DOSSIER`` category renders anything.
* ``dialog_replies`` builds typed :class:`DialogReply` objects for the registered templates
  (``catalog.*``, ``clarify.*``). Their text is rendered by the template engine / authorizer, not
  here. Model drafts, critic notes and cue flags are never rendered.
"""

from __future__ import annotations

from collections.abc import Mapping

from myrabbi.research.dossier_v2 import ResearchDossierV2
from myrabbi.research.engine import render_dossier
from myrabbi.research.model import ReleaseCategory
from myrabbi.validation.dialog import BLOCK_MAX_LINES, DialogReply


def render_text(d: ResearchDossierV2) -> str:
    return render_dossier(d.to_dossier())


def dialog_replies(
    d: ResearchDossierV2, *, trusted_prompts: Mapping[str, str] | None = None
) -> tuple[DialogReply, ...]:
    """Typed replies for ``d``. ``trusted_prompts`` maps a needed-fact key to a prompt that is
    registered with the authorizer; without one, a missing-fact dossier hands over to a rabbi
    (the template never carries a free-text prompt)."""
    cat = d.category
    if cat in (ReleaseCategory.PRACTICAL_REQUIRES_REVIEWED_ANSWER, ReleaseCategory.ESCALATE):
        return (DialogReply("clarify.hand_to_rabbi"),)
    if cat is ReleaseCategory.NEEDS_INFO:
        prompts = trusted_prompts or {}
        for key in d.needed_facts:
            if key in prompts:
                return (DialogReply("clarify.ask", {"prompt": prompts[key]}),)
        return (DialogReply("clarify.hand_to_rabbi"),)
    if cat is not ReleaseCategory.RESEARCH_DOSSIER:
        return ()  # ABSTAIN: the pipeline's fixed notice speaks, not this module
    out: list[DialogReply] = []
    if d.commentary_refs:
        lines = list(d.commentary_refs[:BLOCK_MAX_LINES])
        out.append(DialogReply("catalog.commentary", {"lines": lines}))
    else:
        out.append(DialogReply("catalog.no_commentary"))
    if d.recorded_perspectives:
        rel = [f"{kind}: {other} [{state}]" for kind, other, state in d.recorded_perspectives]
        out.append(DialogReply("catalog.relationships", {"lines": rel[:BLOCK_MAX_LINES]}))
    else:
        out.append(DialogReply("catalog.no_opinions"))
    return tuple(out)
