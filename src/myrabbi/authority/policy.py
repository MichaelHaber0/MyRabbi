"""Configurable, versioned, rabbi-approved authority policy (Phase 2, section 6).

This module is INFRASTRUCTURE ONLY. It ships with no policy content: no ranking of authorities,
no priority rules, no rulings. A topic policy exists only if a qualified human reviewer signed
it (Ed25519, ``ReviewerDirectory``); until then the resolver returns ``NO_APPROVED_POLICY`` and
the pipeline abstains/escalates.

Design points demanded by the directive:

* The registry holds NAMES of authorities/works so profiles and policies can refer to them. It
  records no relationships, periods, seniority or opinions.
* Selecting a primary authority (e.g. a codex) NEVER implies the ruling of an unrelated
  authority; equally it never silences interpretive authorities, exceptions or minhagim: a policy
  lists them explicitly (``interpretive``, ``check_minhag``, ``exceptions``) and the resolver
  returns them so the research engine must examine them.
* Tradition labels (Sephardic, Ashkenazi, Syrian, ...) are categories for display and for
  narrowing; a policy must be anchored on communities and/or declared authorities.
* ``consult_order`` (a priority sequence) may only be non-empty on an approved policy and is the
  reviewer's own statement, never ours.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from myrabbi.authority.scope import ProfileSnapshot
from myrabbi.authority.states import ReviewState
from myrabbi.errors import FailClosedError
from myrabbi.reviewed.directory import ReviewerDirectory
from myrabbi.reviewed.models import payload_bytes


class PolicyError(FailClosedError):
    """Authority-policy invariant violated."""


class TraditionCategory(StrEnum):
    SEPHARDIC = "sephardic"
    ASHKENAZI = "ashkenazi"
    SYRIAN = "syrian"
    MOROCCAN = "moroccan"
    IRAQI = "iraqi"
    YEMENITE = "yemenite"
    CHABAD = "chabad"
    OTHER = "other"
    CUSTOM = "custom"


class AuthorityKind(StrEnum):
    PERSON = "person"
    WORK = "work"


class AuthorityName(BaseModel):
    """A NAME only. No period, rank, relationship or opinion is stored or implied."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    authority_id: str = Field(min_length=1)
    kind: AuthorityKind
    name_en: str
    name_he: str = ""


# Names the directive lists as examples. Listing a name here asserts NOTHING about the person or
# work beyond "profiles and policies may refer to it". UNVERIFIED spellings; native review pending.
SEED_NAMES: tuple[AuthorityName, ...] = (
    AuthorityName(
        authority_id="maran-karo", kind=AuthorityKind.PERSON, name_en="Maran (R. Yosef Karo)"
    ),
    AuthorityName(authority_id="shulchan-aruch", kind=AuthorityKind.WORK, name_en="Shulchan Aruch"),
    AuthorityName(
        authority_id="rema", kind=AuthorityKind.PERSON, name_en="Rema (R. Moshe Isserles)"
    ),
    AuthorityName(authority_id="rambam", kind=AuthorityKind.PERSON, name_en="Rambam (Maimonides)"),
    AuthorityName(
        authority_id="mishnah-berurah", kind=AuthorityKind.WORK, name_en="Mishnah Berurah"
    ),
    AuthorityName(
        authority_id="aruch-hashulchan", kind=AuthorityKind.WORK, name_en="Aruch HaShulchan"
    ),
    AuthorityName(authority_id="ben-ish-chai", kind=AuthorityKind.WORK, name_en="Ben Ish Chai"),
    AuthorityName(authority_id="kaf-hachaim", kind=AuthorityKind.WORK, name_en="Kaf HaChaim"),
    AuthorityName(
        authority_id="rav-ovadia-yosef", kind=AuthorityKind.PERSON, name_en="Rav Ovadia Yosef"
    ),
    AuthorityName(authority_id="yalkut-yosef", kind=AuthorityKind.WORK, name_en="Yalkut Yosef"),
    AuthorityName(
        authority_id="rav-moshe-feinstein", kind=AuthorityKind.PERSON, name_en="Rav Moshe Feinstein"
    ),
)


class AuthorityRegistry:
    def __init__(self, names: tuple[AuthorityName, ...] = SEED_NAMES) -> None:
        self._by_id: dict[str, AuthorityName] = {}
        for n in names:
            self.add(n)

    def add(self, n: AuthorityName) -> None:
        old = self._by_id.get(n.authority_id)
        if old is not None and old != n:
            raise PolicyError("authority id already registered with different content")
        self._by_id[n.authority_id] = n

    def known(self, authority_id: str) -> bool:
        return authority_id in self._by_id

    def names(self) -> list[AuthorityName]:
        return sorted(self._by_id.values(), key=lambda n: n.authority_id)  # id order, not rank


class TopicPolicy(BaseModel):
    """One reviewer-authored policy for one topic and one audience."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    policy_id: str = Field(min_length=1)
    version: int = Field(default=1, ge=1)
    supersedes: int | None = None
    topic: str = Field(min_length=1)
    # audience (must name communities and/or declared authorities - a label alone is not enough)
    communities: frozenset[str] = frozenset()
    declared_authorities: frozenset[str] = frozenset()
    traditions: frozenset[TraditionCategory] = frozenset()  # optional extra narrowing (AND)
    custom_tradition_labels: frozenset[str] = frozenset()
    # what the research engine MUST consult for this audience and topic
    primary: frozenset[str] = Field(min_length=1)
    interpretive: frozenset[str] = frozenset()  # commentators/exception-bearing authorities
    consult_order: tuple[str, ...] = ()  # reviewer-stated priority; empty = unordered
    check_minhag: bool = True
    exceptions: tuple[str, ...] = ()  # reviewer-worded exception conditions to look for
    review_state: ReviewState = ReviewState.UNVERIFIED
    reviewer_id: str | None = None
    reviewer_signature: str | None = None
    note: str = ""

    @model_validator(mode="after")
    def _invariants(self) -> TopicPolicy:
        if not (self.communities or self.declared_authorities):
            raise ValueError("a policy must name communities and/or declared authorities")
        if TraditionCategory.CUSTOM in self.traditions and not self.custom_tradition_labels:
            raise ValueError("custom tradition requires a label")
        if self.consult_order and set(self.consult_order) - (self.primary | self.interpretive):
            raise ValueError("consult_order may only list authorities named in the policy")
        if len(set(self.consult_order)) != len(self.consult_order):
            raise ValueError("duplicate in consult_order")
        if self.review_state is ReviewState.RABBINIC_APPROVED and not (
            self.reviewer_id and self.reviewer_signature
        ):
            raise ValueError("an approved policy requires a signed human reviewer")
        return self


def policy_signing_payload(p: TopicPolicy) -> bytes:
    return payload_bytes(
        "myrabbi/authority-policy/v1",
        p,
        exclude={"reviewer_signature", "review_state", "reviewer_id", "note"},
    )


class PolicyStatus(StrEnum):
    RESOLVED = "resolved"
    NO_APPROVED_POLICY = "no-approved-policy"
    NEEDS_PROFILE = "needs-profile"
    CONFLICT = "conflict"


@dataclass(frozen=True, slots=True)
class PolicyResolution:
    status: PolicyStatus
    policy_id: str | None = None
    policy_version: int | None = None
    primary: frozenset[str] = frozenset()
    interpretive: frozenset[str] = frozenset()
    consult_order: tuple[str, ...] = ()
    check_minhag: bool = True
    exceptions: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()
    # always attached: guards against the two failure modes in the directive
    caveat: str = (
        "Choosing a primary authority does not mean another authority's ruling applies, and it "
        "does not exempt interpretive authorities, exceptions or local custom from review."
    )


class PolicyBook:
    """Versioned store of topic policies. Append-only; approvals re-verified at resolve time."""

    def __init__(
        self,
        directory: ReviewerDirectory,
        registry: AuthorityRegistry | None = None,
        *,
        store_path: Path | None = None,
    ) -> None:
        self._dir = directory
        self._reg = registry or AuthorityRegistry()
        self._versions: dict[str, list[TopicPolicy]] = {}
        self._revoked: set[tuple[str, int]] = set()
        self._path = store_path
        if store_path is not None and store_path.exists():
            self._load(store_path)

    # ---- writes ---------------------------------------------------------------------------

    def propose(self, p: TopicPolicy) -> TopicPolicy:
        if p.review_state is not ReviewState.UNVERIFIED or p.reviewer_id or p.reviewer_signature:
            raise PolicyError("proposals must be unsigned and UNVERIFIED")
        existing = self._versions.get(p.policy_id, [])
        if p.version != len(existing) + 1:
            raise PolicyError("policy versions must be contiguous (new policy = version 1)")
        unknown = (p.primary | p.interpretive | p.declared_authorities) - {
            n.authority_id for n in self._reg.names()
        }
        if unknown:
            raise PolicyError(f"unregistered authority ids: {sorted(unknown)}")
        self._versions.setdefault(p.policy_id, []).append(p)
        self._append({"policy": p.model_dump(mode="json")})
        return p

    def approve(
        self, policy_id: str, version: int, reviewer_id: str, signature: str
    ) -> TopicPolicy:
        p = self._get(policy_id, version)
        if reviewer_id.lower().startswith(("model/", "ai/", "llm/", "bot/")):
            raise PolicyError("a model identity cannot approve a policy")
        if not self._dir.authorized_for(reviewer_id, p.topic):
            raise PolicyError("reviewer not authorised for this topic (or revoked)")
        if not self._dir.verify(reviewer_id, policy_signing_payload(p), signature):
            raise PolicyError("reviewer signature invalid")
        approved = p.model_copy(
            update={
                "review_state": ReviewState.RABBINIC_APPROVED,
                "reviewer_id": reviewer_id,
                "reviewer_signature": signature,
            }
        )
        self._replace(policy_id, version, approved)
        self._append({"policy_state": approved.model_dump(mode="json")})
        return approved

    def revoke(self, policy_id: str, version: int, reviewer_id: str) -> None:
        self._get(policy_id, version)
        if not self._dir.can_revoke(reviewer_id):
            raise PolicyError("reviewer may not revoke")
        self._revoked.add((policy_id, version))
        self._append({"revoke": [policy_id, version, reviewer_id]})

    # ---- reads ----------------------------------------------------------------------------

    def is_live(self, p: TopicPolicy) -> bool:
        """Approved by a currently valid reviewer, not revoked, and the newest approved version."""
        if (p.policy_id, p.version) in self._revoked:
            return False
        if p.review_state is not ReviewState.RABBINIC_APPROVED:
            return False
        rid, sig = p.reviewer_id, p.reviewer_signature
        if rid is None or sig is None:
            return False
        if not self._dir.authorized_for(rid, p.topic):
            return False
        if not self._dir.verify(rid, policy_signing_payload(p), sig):
            return False
        newer = [
            v
            for v in self._versions[p.policy_id]
            if v.version > p.version and v.review_state is ReviewState.RABBINIC_APPROVED
        ]
        return not newer

    def live_policies(self, topic: str) -> list[TopicPolicy]:
        return [
            v
            for versions in self._versions.values()
            for v in versions
            if v.topic == topic and self.is_live(v)
        ]

    def resolve(self, topic: str, profile: ProfileSnapshot) -> PolicyResolution:
        live = self.live_policies(topic)
        if not live:
            return PolicyResolution(
                PolicyStatus.NO_APPROVED_POLICY, reasons=("no rabbi-approved policy for topic",)
            )
        matched: list[TopicPolicy] = []
        missing = False
        for p in live:
            verdict = self._matches(p, profile)
            if verdict is True:
                matched.append(p)
            elif verdict is None:
                missing = True
        if len(matched) > 1:
            return PolicyResolution(
                PolicyStatus.CONFLICT,
                reasons=(
                    "multiple approved policies match: "
                    + ", ".join(sorted(p.policy_id for p in matched)),
                ),
            )
        if not matched:
            return PolicyResolution(
                PolicyStatus.NEEDS_PROFILE if missing else PolicyStatus.NO_APPROVED_POLICY,
                reasons=(
                    "profile lacks declarations a policy needs"
                    if missing
                    else "no approved policy covers this audience",
                ),
            )
        p = matched[0]
        return PolicyResolution(
            PolicyStatus.RESOLVED,
            policy_id=p.policy_id,
            policy_version=p.version,
            primary=p.primary,
            interpretive=p.interpretive,
            consult_order=p.consult_order,
            check_minhag=p.check_minhag,
            exceptions=p.exceptions,
        )

    # ---- internals ------------------------------------------------------------------------

    @staticmethod
    def _matches(p: TopicPolicy, prof: ProfileSnapshot) -> bool | None:
        """True = audience matches; False = declared facts exclude it; None = profile silent."""
        checks: list[bool | None] = []
        if p.communities:
            checks.append(None if not prof.communities else bool(p.communities & prof.communities))
        if p.declared_authorities:
            have = prof.authorities | prof.authorities_for(p.topic)
            checks.append(None if not have else bool(p.declared_authorities & have))
        if p.traditions and TraditionCategory.CUSTOM not in p.traditions:
            want = {t.value for t in p.traditions}
            checks.append(None if not prof.traditions else bool(want & prof.traditions))
        # Any one audience anchor (community OR declared authority) suffices; traditions narrow.
        anchors = checks[: bool(p.communities) + bool(p.declared_authorities)]
        narrowing = checks[len(anchors) :]
        if any(a is True for a in anchors) and all(n is True for n in narrowing):
            return True
        if any(n is False for n in narrowing) or all(a is False for a in anchors):
            return False
        return None

    def _get(self, policy_id: str, version: int) -> TopicPolicy:
        for v in self._versions.get(policy_id, []):
            if v.version == version:
                return v
        raise PolicyError("unknown policy/version")

    def _replace(self, policy_id: str, version: int, new: TopicPolicy) -> None:
        self._versions[policy_id][version - 1] = new

    def _append(self, rec: dict[str, object]) -> None:
        if self._path is None:
            return
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")

    def _load(self, path: Path) -> None:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            if "policy" in rec:
                p = TopicPolicy.model_validate(rec["policy"])
                self._versions.setdefault(p.policy_id, []).append(p)
            elif "policy_state" in rec:
                p = TopicPolicy.model_validate(rec["policy_state"])
                self._replace(p.policy_id, p.version, p)  # re-verified lazily in is_live()
            elif "revoke" in rec:
                pid, ver, _rid = rec["revoke"]
                self._revoked.add((pid, int(ver)))
            else:
                raise PolicyError("unknown record in policy store")
