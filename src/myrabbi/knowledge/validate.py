"""Proof obligations for a ``Composition``.

``validate_composition`` re-derives the output from the store and checks, for EVERY fragment, that

1. its record is still usable (latest, approved, hash-bound, signature valid, not revoked,
   production rules) - so a revocation after composing makes the composition invalid;
2. a template fragment equals the fixed template text exactly;
3. a record fragment equals the exact value of the named field of that record;
4. ``text`` is the concatenation of the fragments, and
5. the set of characters of ``text`` is a subset of (characters of the fixed templates) united with
   (characters of the text fields of the cited approved records).

(2)-(4) are exact. (5) is the property "no character that is not from approved records or
templates".
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict

from myrabbi.knowledge.models import Claim, KnowledgeRecord, Module, Term
from myrabbi.knowledge.output import TEMPLATES, Composition
from myrabbi.knowledge.store import KnowledgeStore

_EVIDENCE = re.compile(r"^evidence\.(\d{1,2})\.(ref|version_title)$")


class ValidationReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    ok: bool
    problems: tuple[str, ...] = ()


def field_value(record: KnowledgeRecord, field: str) -> str | None:
    """The exact text of ``field`` in ``record``, or None if no such renderable field."""
    if isinstance(record, Claim):
        if field in ("statement", "attribution"):
            return str(getattr(record, field))
        m = _EVIDENCE.match(field)
        if m and int(m[1]) < len(record.evidence):
            ev = record.evidence[int(m[1])].citation
            return ev.ref if m[2] == "ref" else ev.version_title
    elif isinstance(record, Term):
        if field in ("term", "definition"):
            return str(getattr(record, field))
    elif isinstance(record, Module) and field == "title":
        return record.title
    return None


def record_alphabet(record: KnowledgeRecord) -> frozenset[str]:
    chars: set[str] = set()
    if isinstance(record, Claim):
        chars.update(record.statement, record.attribution)
        for ev in record.evidence:
            chars.update(ev.citation.ref, ev.citation.version_title)
    elif isinstance(record, Term):
        chars.update(record.term, record.definition)
    elif isinstance(record, Module):
        chars.update(record.title)
    return frozenset(chars)


TEMPLATE_ALPHABET: frozenset[str] = frozenset("".join(TEMPLATES.values()))


def validate_composition(comp: Composition, store: KnowledgeStore) -> ValidationReport:
    problems: list[str] = []
    cited: dict[tuple[str, int], KnowledgeRecord] = {}
    for i, f in enumerate(comp.fragments):
        key = (f.record_id, f.version)
        if key not in cited:
            chk = store.check(f.record_id, f.version)
            if chk.record is None:
                problems.append(f"fragment {i}: record {f.record_id} v{f.version} unusable")
                continue
            cited[key] = chk.record
        rec = cited[key]
        if f.kind == "template":
            if f.template_id not in TEMPLATES or f.text != TEMPLATES[f.template_id or ""]:
                problems.append(f"fragment {i}: not a fixed template")
        else:
            value = field_value(rec, f.field or "")
            if value is None or f.text != value:
                problems.append(f"fragment {i}: not the exact field value of its record")
    if comp.text != "".join(f.text for f in comp.fragments):
        problems.append("text is not the concatenation of its fragments")
    allowed = set(TEMPLATE_ALPHABET)
    for rec in cited.values():
        allowed |= record_alphabet(rec)
    stray = sorted(set(comp.text) - allowed)
    if stray:
        problems.append(f"{len(stray)} character(s) not from approved records or templates")
    for ref in comp.refs:
        rec2 = cited.get((ref.record_id, ref.version))
        if rec2 is None or rec2.content_hash() != ref.content_hash:
            problems.append("a pinned reference does not match the cited record")
    return ValidationReport(ok=not problems, problems=tuple(problems))
