"""Deterministic ``Composer``: answers assembled ONLY from approved knowledge records.

* The only inputs are record ids, a declared ``ProfileSnapshot`` and the authority-policy version.
  There is no parameter that carries text, so there is no free-text path and no novel ruling.
* The output is the concatenation of whole fields of approved records and the fixed templates in
  ``output.TEMPLATES``; every fragment names the record it comes from.
* It returns a typed ``Abstain`` (never a best effort) when any selected or required record is
  missing, revoked, unapproved, edited after approval, out of scope for the profile, stale,
  synthetic in production; when a pinned reference no longer matches; when a ``disputes``
  relationship touches the selection but the counterpart is not selected; or when a module
  connective would assert a relation no approved ``Relationship`` backs (an invented connection).
* If selected claims dispute each other it presents ALL positions side by side, in the order the
  caller or module gave, with their sources, and states that it does not choose.
* Every composition is re-validated (``validate_composition``) before it is returned; any internal
  error becomes ``Abstain(INTERNAL_ERROR)``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from myrabbi.authority.scope import ProfileSnapshot, ScopeStatus, match_scope
from myrabbi.knowledge import store as st
from myrabbi.knowledge.models import (
    RECORD_ID,
    Claim,
    Connective,
    KnowledgeRecord,
    Module,
    RecordRef,
    Relationship,
    RelationshipKind,
    Term,
)
from myrabbi.knowledge.output import (
    MAX_OUTPUT_CHARS,
    TEMPLATES,
    Abstain,
    AbstainReason,
    Composition,
    Fragment,
)
from myrabbi.knowledge.store import KnowledgeStore
from myrabbi.knowledge.validate import validate_composition

MAX_SELECTION = 20

_PRIORITY: tuple[tuple[str, AbstainReason], ...] = (
    (st.REVOKED, AbstainReason.REVOKED),
    (st.SYNTHETIC_IN_PRODUCTION, AbstainReason.SYNTHETIC_IN_PRODUCTION),
    (st.NOT_APPROVED, AbstainReason.UNAPPROVED),
    (st.APPROVAL_MISSING, AbstainReason.UNAPPROVED),
    (st.HASH_MISMATCH, AbstainReason.INVALID_APPROVAL),
    (st.SIGNATURE_INVALID, AbstainReason.INVALID_APPROVAL),
    (st.NOT_AUTHORISED, AbstainReason.INVALID_APPROVAL),
    (st.SYNTHETIC_MISMATCH, AbstainReason.INVALID_APPROVAL),
    (st.SUPERSEDED, AbstainReason.SUPERSEDED),
    ("MISSING", AbstainReason.MISSING_RECORD),
)

_RELATIONAL: dict[Connective, tuple[RelationshipKind, str]] = {
    Connective.COMMENTARY_ON: (RelationshipKind.COMMENTARY_ON, "conn.commentary_on"),
    Connective.CODIFIES: (RelationshipKind.CODIFIES, "conn.codifies"),
}
_STRUCTURAL: dict[Connective, str] = {Connective.NEXT: "conn.next", Connective.ALSO: "conn.also"}


def _abstain_for(reasons: tuple[str, ...], record_id: str) -> Abstain:
    for code, reason in _PRIORITY:
        if code in reasons:
            return Abstain(reason=reason, record_ids=(record_id,), codes=reasons)
    return Abstain(reason=AbstainReason.INVALID_APPROVAL, record_ids=(record_id,), codes=reasons)


@dataclass(frozen=True)
class _Item:
    record: Claim | Term
    connective: Connective
    backing: Relationship | None = None  # approved relationship that justifies the connective


class Composer:
    def __init__(self, store: KnowledgeStore) -> None:
        self._store = store

    # ---- public API ---------------------------------------------------------------------------

    def compose_records(
        self, record_ids: Sequence[str], profile: ProfileSnapshot, *, policy_version: str
    ) -> Composition | Abstain:
        """Compose the named Claim/Term records, in the given order."""
        try:
            ids = list(dict.fromkeys(record_ids))
            if not ids:
                return Abstain(reason=AbstainReason.NOTHING_SELECTED)
            if len(ids) > MAX_SELECTION:
                return Abstain(reason=AbstainReason.TOO_MANY_RECORDS)
            if any(not RECORD_ID.fullmatch(i) for i in ids):
                return Abstain(reason=AbstainReason.BAD_RECORD_ID)
            items: list[_Item] = []
            for rid in ids:
                got = self._resolve(rid, None, profile, policy_version)
                if isinstance(got, Abstain):
                    return got
                items.append(_Item(got, Connective.NONE))
            return self._assemble(None, items, profile, policy_version)
        except Exception:  # fail closed
            return Abstain(reason=AbstainReason.INTERNAL_ERROR)

    def compose_module(
        self, module_id: str, profile: ProfileSnapshot, *, policy_version: str
    ) -> Composition | Abstain:
        """Compose an approved ``Module``: its pinned items in order with its fixed connectives."""
        try:
            if not RECORD_ID.fullmatch(module_id):
                return Abstain(reason=AbstainReason.BAD_RECORD_ID)
            chk = self._store.check(module_id)
            if chk.record is None:
                return _abstain_for(chk.reasons, module_id)
            mod = chk.record
            if not isinstance(mod, Module):
                return Abstain(reason=AbstainReason.WRONG_RECORD_KIND, record_ids=(module_id,))
            problem = self._scope_problem(mod, profile, policy_version)
            if problem is not None:
                return problem
            return self._compose_module(mod, profile, policy_version)
        except Exception:  # fail closed
            return Abstain(reason=AbstainReason.INTERNAL_ERROR)

    # ---- resolution ---------------------------------------------------------------------------

    def _resolve(
        self,
        record_id: str,
        pin: RecordRef | None,
        profile: ProfileSnapshot,
        policy_version: str,
    ) -> Claim | Term | Abstain:
        chk = self._store.check(record_id, pin.version if pin else None)
        if chk.record is None:
            return _abstain_for(chk.reasons, record_id)
        rec = chk.record
        if pin is not None and rec.content_hash() != pin.content_hash:
            return Abstain(reason=AbstainReason.PINNED_RECORD_CHANGED, record_ids=(record_id,))
        if not isinstance(rec, (Claim, Term)):
            return Abstain(reason=AbstainReason.WRONG_RECORD_KIND, record_ids=(record_id,))
        problem = self._scope_problem(rec, profile, policy_version)
        return problem if problem is not None else rec

    @staticmethod
    def _scope_problem(
        rec: KnowledgeRecord, profile: ProfileSnapshot, policy_version: str
    ) -> Abstain | None:
        """None if the record applies to this profile; otherwise the reason it does not."""
        if rec.scope is None:  # universal=True (the reviewer's explicit assertion)
            return None
        v = match_scope(rec.scope, profile, policy_version=policy_version)
        if v.status is ScopeStatus.MATCH:
            return None
        ids = (rec.record_id,)
        if v.status in (ScopeStatus.INSUFFICIENT_PROFILE, ScopeStatus.CIRCUMSTANCE_MISSING):
            return Abstain(
                reason=AbstainReason.NEEDS_PROFILE_INFO,
                record_ids=ids,
                needs=v.needs,
                codes=v.reasons,
            )
        if v.status is ScopeStatus.STALE_POLICY:
            return Abstain(reason=AbstainReason.STALE_POLICY, record_ids=ids, codes=v.reasons)
        return Abstain(reason=AbstainReason.OUT_OF_SCOPE, record_ids=ids, codes=v.reasons)

    def _relationship_applies(
        self, rel: Relationship, profile: ProfileSnapshot, policy_version: str
    ) -> bool | Abstain:
        """True if the relationship applies to this profile, False if it provably does not;
        an Abstain if applicability cannot be decided from the profile."""
        problem = self._scope_problem(rel, profile, policy_version)
        if problem is None:
            return True
        if problem.reason in (AbstainReason.NEEDS_PROFILE_INFO, AbstainReason.STALE_POLICY):
            return problem
        return False

    # ---- modules ------------------------------------------------------------------------------

    def _compose_module(
        self, mod: Module, profile: ProfileSnapshot, policy_version: str
    ) -> Composition | Abstain:
        items: list[_Item] = []
        for idx, mi in enumerate(mod.items):
            got = self._resolve(mi.ref.record_id, mi.ref, profile, policy_version)
            if isinstance(got, Abstain):
                return got
            backing: Relationship | None = None
            conn = mi.connective
            if idx == 0 and conn is not Connective.NONE:
                return Abstain(reason=AbstainReason.MODULE_INVALID, record_ids=(mod.record_id,))
            if conn in _RELATIONAL:
                prev = items[idx - 1].record
                if not (isinstance(got, Claim) and isinstance(prev, Claim)):
                    return Abstain(reason=AbstainReason.MODULE_INVALID, record_ids=(mod.record_id,))
                found = self._find_backing(conn, got, prev, profile, policy_version)
                if isinstance(found, Abstain):
                    return found
                backing = found
            items.append(_Item(got, conn, backing))
        return self._assemble(mod, items, profile, policy_version)

    def _find_backing(
        self,
        conn: Connective,
        this: Claim,
        previous: Claim,
        profile: ProfileSnapshot,
        policy_version: str,
    ) -> Relationship | Abstain:
        kind = _RELATIONAL[conn][0]
        for rel in self._store.eligible_relationships(kind):
            if rel.subject != this.ref() or rel.object != previous.ref():
                continue
            ok = self._relationship_applies(rel, profile, policy_version)
            if isinstance(ok, Abstain):
                return ok
            if ok:
                return rel
        return Abstain(
            reason=AbstainReason.NEEDS_CONNECTING_CLAIM,
            record_ids=(this.record_id, previous.record_id),
        )

    # ---- disputes -----------------------------------------------------------------------------

    def _dispute_groups(
        self, claims: dict[str, Claim], profile: ProfileSnapshot, policy_version: str
    ) -> tuple[list[tuple[list[str], Relationship]], Abstain | None]:
        """Connected components (size >= 2) of the selected claims under approved, applicable
        ``disputes`` relationships, each with the first relationship that created it."""
        edges: list[tuple[str, str, Relationship]] = []
        for rel in self._store.eligible_relationships(RelationshipKind.DISPUTES):
            a, b = rel.subject, rel.object
            if a.record_id not in claims and b.record_id not in claims:
                continue
            applies = self._relationship_applies(rel, profile, policy_version)
            if isinstance(applies, Abstain):
                return [], applies
            if not applies:
                continue
            if a.record_id not in claims or b.record_id not in claims:
                return [], Abstain(
                    reason=AbstainReason.DISPUTE_COUNTERPART_NOT_SELECTED,
                    record_ids=(a.record_id, b.record_id),
                )
            for end in (a, b):
                sel = claims[end.record_id]
                if sel.version != end.version or sel.content_hash() != end.content_hash:
                    return [], Abstain(
                        reason=AbstainReason.PINNED_RECORD_CHANGED, record_ids=(end.record_id,)
                    )
            edges.append((a.record_id, b.record_id, rel))
        parent = {cid: cid for cid in claims}

        def find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for a_id, b_id, _rel in edges:
            parent[find(a_id)] = find(b_id)
        order = list(claims)  # selection order
        groups: dict[str, list[str]] = {}
        for cid in order:
            groups.setdefault(find(cid), []).append(cid)
        out: list[tuple[list[str], Relationship]] = []
        for members in groups.values():
            if len(members) < 2:
                continue
            first = next(rel for a_id, b_id, rel in edges if a_id in members or b_id in members)
            out.append((members, first))
        return out, None

    # ---- assembly -----------------------------------------------------------------------------

    def _assemble(
        self,
        module: Module | None,
        items: list[_Item],
        profile: ProfileSnapshot,
        policy_version: str,
    ) -> Composition | Abstain:
        claims = {i.record.record_id: i.record for i in items if isinstance(i.record, Claim)}
        groups, abstain = self._dispute_groups(claims, profile, policy_version)
        if abstain is not None:
            return abstain
        group_of = {cid: g for g in groups for cid in g[0]}
        by_id = {i.record.record_id: i for i in items}
        frags: list[Fragment] = []

        def tmpl(tid: str, owner: KnowledgeRecord) -> None:
            frags.append(
                Fragment(
                    kind="template",
                    text=TEMPLATES[tid],
                    record_id=owner.record_id,
                    version=owner.version,
                    template_id=tid,
                )
            )

        def text(owner: KnowledgeRecord, field: str, value: str) -> None:
            frags.append(
                Fragment(
                    kind="record",
                    text=value,
                    record_id=owner.record_id,
                    version=owner.version,
                    field=field,
                )
            )

        def sources(c: Claim) -> None:
            tmpl("source.open", c)
            for i, ev in enumerate(c.evidence):
                if i:
                    tmpl("source.sep", c)
                text(c, f"evidence.{i}.ref", ev.citation.ref)
                tmpl("source.paren_open", c)
                text(c, f"evidence.{i}.version_title", ev.citation.version_title)
                tmpl("source.paren_close", c)
            tmpl("source.close", c)

        def body(rec: Claim | Term) -> None:
            if isinstance(rec, Claim):
                text(rec, "statement", rec.statement)
                sources(rec)
            else:
                text(rec, "term", rec.term)
                tmpl("term.sep", rec)
                text(rec, "definition", rec.definition)

        if module is not None:
            text(module, "title", module.title)
        emitted: set[str] = set()
        first_block = module is None
        for item in items:
            rid = item.record.record_id
            if rid in emitted:
                continue
            if not first_block:
                tmpl("sep.paragraph", module or item.record)
            first_block = False
            grp = group_of.get(rid)
            if grp is None:
                if item.connective in _STRUCTURAL:
                    tmpl(_STRUCTURAL[item.connective], item.record)
                elif item.backing is not None:
                    tmpl(_RELATIONAL[item.connective][1], item.backing)
                body(item.record)
                emitted.add(rid)
                continue
            members, rel = grp
            if any(by_id[m].connective in _RELATIONAL for m in members) or any(
                by_id[m].connective is not Connective.NONE for m in members[1:]
            ):
                return Abstain(reason=AbstainReason.MODULE_INVALID, record_ids=tuple(members))
            if item.connective in _STRUCTURAL:
                tmpl(_STRUCTURAL[item.connective], item.record)
            tmpl("dispute.intro", rel)
            for n, mid in enumerate(members):
                claim = claims[mid]
                tmpl("sep.paragraph", claim)
                tmpl("dispute.one" if n == 0 else "dispute.another", claim)
                if claim.attribution:
                    tmpl("dispute.attr_open", claim)
                    text(claim, "attribution", claim.attribution)
                    tmpl("dispute.attr_close", claim)
                tmpl("dispute.colon", claim)
                body(claim)
                emitted.add(mid)
        full = "".join(f.text for f in frags)
        if len(full) > MAX_OUTPUT_CHARS:
            return Abstain(reason=AbstainReason.TOO_LARGE)
        cited = list(dict.fromkeys((f.record_id, f.version) for f in frags))
        refs: list[RecordRef] = []
        for rid, ver in cited:
            rec = self._store.get(rid, ver)
            if rec is None:
                return Abstain(reason=AbstainReason.INTERNAL_ERROR)
            refs.append(rec.ref())
        comp = Composition(
            text=full,
            fragments=tuple(frags),
            refs=tuple(refs),
            disputed=tuple(tuple(g[0]) for g in groups),
        )
        if not validate_composition(comp, self._store).ok:
            return Abstain(reason=AbstainReason.VALIDATION_FAILED)
        return comp
