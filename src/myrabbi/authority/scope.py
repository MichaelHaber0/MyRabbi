"""Privacy-minimised verification snapshot and scope matching (Phase 2, sections 3A/3B).

``ProfileSnapshot`` is the ONLY view of a user that verification sees. It contains opaque
identifiers the user *declared* (never free text, name, phone, location or message text, and
never anything inferred) plus the confirmed circumstances of the *current* question.

``ScopeSpec`` states exactly whom and what a reviewed answer / annotation applies to.
Invariants:
* A general tradition label (Sephardic, Ashkenazi, ...) can NEVER authorise a personalised
  practical ruling by itself: a scope must name at least one of communities, primary
  authorities, topic authorities or required customs (checked at construction).
* Unknown is not "no": a profile that lacks a needed declaration yields INSUFFICIENT_PROFILE
  (-> ask or escalate), never MATCH. A confirmed conflicting fact yields NO_MATCH/EXCLUDED.
  This holds for *excluded* circumstances and customs too (Phase 3): an exclusion that was never
  asked about is unknown, not absent; a custom counts as absent only if the user explicitly
  denied following it (``denied_customs``).
* Overlap is not compatibility (Phase 3): if the user declared authorities / traditions /
  communities that the scope does not cover, the answer was reviewed for only part of what the
  user follows and may disagree with the rest -> UNRESOLVED_CONFLICT (escalate; the user can
  resolve authority overlaps by naming the authority they follow for the topic).
* Matching is deterministic set logic; there is no similarity score and no default tradition.
"""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

UNKNOWN_VALUES = frozenset({"", "unknown", "unsure", "not-sure", "?"})


def _canon(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class ProfileSnapshot(BaseModel):
    """Declared attributes relevant to verification. Frozen; digest binds all of it."""

    model_config = ConfigDict(frozen=True)

    version: str = Field(min_length=1)
    digest: str = Field(min_length=1)
    tradition: str | None = None  # the single declared tradition, if exactly one
    traditions: frozenset[str] = frozenset()
    communities: frozenset[str] = frozenset()
    authorities: frozenset[str] = frozenset()  # general declared authorities/posekim/works
    topic_authorities: tuple[tuple[str, frozenset[str]], ...] = ()  # (topic, authorities)
    customs: frozenset[str] = frozenset()  # declared minhagim (ids)
    denied_customs: frozenset[str] = (
        frozenset()
    )  # customs the user explicitly said they do NOT follow
    circumstances: tuple[tuple[str, str], ...] = ()  # confirmed facts for THIS question

    @model_validator(mode="after")
    def _single_tradition_consistency(self) -> ProfileSnapshot:
        if self.tradition is not None and self.tradition not in self.traditions:
            object.__setattr__(self, "traditions", self.traditions | {self.tradition})
        if self.tradition is None and len(self.traditions) == 1:
            object.__setattr__(self, "tradition", next(iter(self.traditions)))
        return self

    @classmethod
    def build(
        cls,
        *,
        version: str,
        traditions: frozenset[str] = frozenset(),
        communities: frozenset[str] = frozenset(),
        authorities: frozenset[str] = frozenset(),
        topic_authorities: dict[str, frozenset[str]] | None = None,
        customs: frozenset[str] = frozenset(),
        denied_customs: frozenset[str] = frozenset(),
        circumstances: dict[str, str] | None = None,
    ) -> ProfileSnapshot:
        ta = tuple(sorted((t, frozenset(a)) for t, a in (topic_authorities or {}).items()))
        circ = tuple(sorted((circumstances or {}).items()))
        body = {
            "t": sorted(traditions),
            "c": sorted(communities),
            "a": sorted(authorities),
            "ta": [(t, sorted(a)) for t, a in ta],
            "m": sorted(customs),
            "f": list(circ),
            "v": version,
        }
        if denied_customs:  # only when present, so digests of existing profiles are unchanged
            body["dm"] = sorted(denied_customs)
        return cls(
            version=version,
            digest=hashlib.sha256(_canon(body).encode()).hexdigest(),
            traditions=traditions,
            communities=communities,
            authorities=authorities,
            topic_authorities=ta,
            customs=customs,
            denied_customs=denied_customs,
            circumstances=circ,
        )

    def authorities_for(self, topic: str) -> frozenset[str]:
        """Topic-specific declaration wins for that topic; otherwise the general ones."""
        for t, auths in self.topic_authorities:
            if t == topic:
                return auths
        return self.authorities

    def fact(self, key: str) -> str | None:
        for k, v in self.circumstances:
            if k == key:
                return None if v.casefold() in UNKNOWN_VALUES else v
        return None

    def with_circumstances(self, facts: dict[str, str]) -> ProfileSnapshot:
        """A new snapshot (new digest) with confirmed question-specific facts added."""
        merged = dict(self.circumstances)
        merged.update(facts)
        return ProfileSnapshot.build(
            version=self.version,
            traditions=self.traditions,
            communities=self.communities,
            authorities=self.authorities,
            topic_authorities={t: a for t, a in self.topic_authorities},
            customs=self.customs,
            denied_customs=self.denied_customs,
            circumstances=merged,
        )


NO_PROFILE = ProfileSnapshot(version="none", digest="none")


class ScopeStatus(StrEnum):
    MATCH = "match"
    NO_MATCH = "no-match"  # a declared fact conflicts with the scope
    EXCLUDED = "excluded"  # an excluded custom/circumstance applies
    INSUFFICIENT_PROFILE = "insufficient-profile"  # a needed declaration is absent
    CIRCUMSTANCE_MISSING = "circumstance-missing"  # a needed fact for this question is unknown
    STALE_POLICY = "stale-policy"  # reviewed under a different authority-policy version
    UNRESOLVED_CONFLICT = "unresolved-conflict"  # declared authorities/traditions/customs clash


class CircumstanceRule(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str = Field(min_length=1)
    allowed: frozenset[str] = Field(min_length=1)


class ExceptionRule(BaseModel):
    """If ``key == value`` the reviewed answer must NOT be used (escalate instead).
    ``must_ask``: when the key is unknown the fact has to be asked before the answer applies."""

    model_config = ConfigDict(frozen=True)

    key: str = Field(min_length=1)
    value: str = Field(min_length=1)
    note: str = ""
    must_ask: bool = True


class ScopeSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    topic: str = Field(min_length=1)
    traditions: frozenset[str] = frozenset()
    communities: frozenset[str] = frozenset()
    primary_authorities: frozenset[str] = frozenset()
    topic_authorities: frozenset[str] = frozenset()
    required_customs: frozenset[str] = frozenset()
    excluded_customs: frozenset[str] = frozenset()
    required_circumstances: tuple[CircumstanceRule, ...] = ()
    excluded_circumstances: tuple[tuple[str, str], ...] = ()
    exceptions: tuple[ExceptionRule, ...] = ()
    authority_policy_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def _a_tradition_label_alone_is_never_a_scope(self) -> ScopeSpec:
        if not (
            self.communities
            or self.primary_authorities
            or self.topic_authorities
            or self.required_customs
        ):
            raise ValueError(
                "scope must name communities, authorities or customs; a tradition label "
                "alone cannot authorise a personalised ruling"
            )
        return self


class ScopeVerdict(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: ScopeStatus
    reasons: tuple[str, ...] = ()
    needs: tuple[
        str, ...
    ] = ()  # profile fields / fact keys that would resolve INSUFFICIENT/MISSING


def match_scope(spec: ScopeSpec, profile: ProfileSnapshot, *, policy_version: str) -> ScopeVerdict:
    """Deterministic applicability of ``spec`` to ``profile``. First failing rule decides,
    ordered so that explicit conflicts outrank missing information."""
    if spec.authority_policy_version != policy_version:
        return ScopeVerdict(status=ScopeStatus.STALE_POLICY, reasons=("POLICY_VERSION_CHANGED",))

    both = spec.excluded_customs & profile.customs & profile.denied_customs
    if both:
        return ScopeVerdict(
            status=ScopeStatus.UNRESOLVED_CONFLICT,
            reasons=("CUSTOM_BOTH_DECLARED_AND_DENIED",),
            needs=tuple(f"custom:{c}" for c in sorted(both)),
        )
    if spec.excluded_customs & profile.customs:
        return ScopeVerdict(status=ScopeStatus.EXCLUDED, reasons=("EXCLUDED_CUSTOM_DECLARED",))
    for key, val in spec.excluded_circumstances:
        if profile.fact(key) == val:
            return ScopeVerdict(
                status=ScopeStatus.EXCLUDED, reasons=(f"EXCLUDED_CIRCUMSTANCE:{key}",)
            )
    for ex in spec.exceptions:
        if profile.fact(ex.key) == ex.value:
            return ScopeVerdict(
                status=ScopeStatus.EXCLUDED, reasons=(f"EXCEPTION_TRIGGERED:{ex.key}",)
            )

    conflicts: list[str] = []
    unresolved: list[str] = []
    needs: list[str] = []
    resolve_needs: list[str] = []

    def check_set(
        required: frozenset[str],
        have: frozenset[str],
        label: str,
        conflict_code: str,
        partial_code: str,
        resolve_need: str | None = None,
    ) -> None:
        if not required:
            return
        if not have:
            needs.append(label)
        elif not (required & have):
            conflicts.append(conflict_code)
        elif have - required:
            # Overlap is not compatibility: the user also follows something this scope was
            # never reviewed for.
            unresolved.append(partial_code)
            if resolve_need:
                resolve_needs.append(resolve_need)

    check_set(
        spec.traditions,
        profile.traditions,
        "tradition",
        "TRADITION_MISMATCH",
        "DECLARED_TRADITIONS_NOT_ALL_COVERED",
    )
    check_set(
        spec.communities,
        profile.communities,
        "community",
        "COMMUNITY_MISMATCH",
        "DECLARED_COMMUNITIES_NOT_ALL_COVERED",
    )
    check_set(
        spec.primary_authorities,
        profile.authorities_for(spec.topic),
        "authorities",
        "AUTHORITY_MISMATCH",
        "DECLARED_AUTHORITIES_NOT_ALL_COVERED",
        f"topic-authority:{spec.topic}",
    )
    if spec.topic_authorities:
        declared = next((a for t, a in profile.topic_authorities if t == spec.topic), frozenset())
        check_set(
            spec.topic_authorities,
            declared,
            f"topic-authority:{spec.topic}",
            "TOPIC_AUTHORITY_MISMATCH",
            "DECLARED_TOPIC_AUTHORITIES_NOT_ALL_COVERED",
            f"topic-authority:{spec.topic}",
        )
    if spec.required_customs and not spec.required_customs <= profile.customs:
        needs.append("customs")  # absence of a declaration is unknown, not a denial
    for c in sorted(spec.excluded_customs - profile.denied_customs):
        needs.append(f"custom:{c}")  # never asked about -> unknown, not absent

    for rule in spec.required_circumstances:
        fact = profile.fact(rule.key)
        if fact is None:
            needs.append(f"fact:{rule.key}")
        elif fact not in rule.allowed:
            conflicts.append(f"CIRCUMSTANCE_OUTSIDE_SCOPE:{rule.key}")
    for key, _val in spec.excluded_circumstances:
        if profile.fact(key) is None:
            needs.append(f"fact:{key}")  # an exclusion nobody checked is not an exclusion absent
    for ex in spec.exceptions:
        if ex.must_ask and profile.fact(ex.key) is None:
            needs.append(f"fact:{ex.key}")

    if conflicts:
        return ScopeVerdict(status=ScopeStatus.NO_MATCH, reasons=tuple(conflicts))
    if unresolved:
        return ScopeVerdict(
            status=ScopeStatus.UNRESOLVED_CONFLICT,
            reasons=tuple(unresolved),
            needs=tuple(dict.fromkeys(resolve_needs)),
        )
    fact_needs = tuple(dict.fromkeys(n for n in needs if n.startswith("fact:")))
    profile_needs = tuple(dict.fromkeys(n for n in needs if not n.startswith("fact:")))
    if profile_needs:
        return ScopeVerdict(
            status=ScopeStatus.INSUFFICIENT_PROFILE,
            reasons=("PROFILE_LACKS_SCOPE_DECLARATION",),
            needs=profile_needs + fact_needs,
        )
    if fact_needs:
        return ScopeVerdict(
            status=ScopeStatus.CIRCUMSTANCE_MISSING,
            reasons=("QUESTION_FACTS_MISSING",),
            needs=fact_needs,
        )
    return ScopeVerdict(status=ScopeStatus.MATCH, reasons=("SCOPE_MATCHES_DECLARED_PROFILE",))
