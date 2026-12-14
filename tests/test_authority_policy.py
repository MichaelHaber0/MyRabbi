"""Authority policy engine: infrastructure only; nothing resolves without a signed policy."""

from __future__ import annotations

from pathlib import Path

import pytest

from myrabbi.authority.policy import (
    AuthorityKind,
    AuthorityName,
    AuthorityRegistry,
    PolicyBook,
    PolicyError,
    PolicyStatus,
    TopicPolicy,
    TraditionCategory,
    policy_signing_payload,
)
from myrabbi.authority.scope import ProfileSnapshot
from myrabbi.authority.states import ReviewState
from myrabbi.reviewed import ReviewerDirectory, ReviewerKey
from tests.reviewed_helpers import enroll


def _reg() -> AuthorityRegistry:
    reg = AuthorityRegistry(())
    for a in ("synth-a", "synth-b", "synth-c"):
        reg.add(AuthorityName(authority_id=a, kind=AuthorityKind.PERSON, name_en=a))
    return reg


def _book(path: Path | None = None) -> tuple[PolicyBook, ReviewerDirectory]:
    d = ReviewerDirectory(production=False)
    return PolicyBook(d, _reg(), store_path=path), d


def _pol(pid: str = "p1", **kw: object) -> TopicPolicy:
    base: dict[str, object] = {
        "policy_id": pid,
        "topic": "t1",
        "communities": frozenset({"comm-a"}),
        "primary": frozenset({"synth-a"}),
    }
    base.update(kw)
    return TopicPolicy.model_validate(base)


def _prof(**kw: object) -> ProfileSnapshot:
    return ProfileSnapshot.build(version="v", **kw)  # type: ignore[arg-type]


def _approved(book: PolicyBook, d: ReviewerDirectory, p: TopicPolicy | None = None) -> TopicPolicy:
    key = enroll(d, "human/synthetic-1", topics=frozenset({"t1"}))
    p = book.propose(p or _pol())
    return book.approve(
        p.policy_id, p.version, "human/synthetic-1", key.sign(policy_signing_payload(p))
    )


def test_ships_with_no_policy_content_and_names_carry_no_claims() -> None:
    book, _ = _book()
    r = book.resolve("anything", _prof(communities=frozenset({"comm-a"})))
    assert r.status is PolicyStatus.NO_APPROVED_POLICY
    assert not hasattr(AuthorityName, "rank") and "rank" not in AuthorityName.model_fields
    names = {n.authority_id for n in AuthorityRegistry().names()}
    assert {"maran-karo", "rema", "kaf-hachaim", "ben-ish-chai", "rav-moshe-feinstein"} <= names


def test_a_tradition_label_alone_cannot_anchor_a_policy() -> None:
    with pytest.raises(ValueError, match="communities and/or declared authorities"):
        TopicPolicy.model_validate(
            {
                "policy_id": "p",
                "topic": "t1",
                "primary": frozenset({"synth-a"}),
                "traditions": frozenset({TraditionCategory.SEPHARDIC}),
            }
        )


def test_unapproved_policy_never_resolves() -> None:
    book, _ = _book()
    book.propose(_pol())
    assert (
        book.resolve("t1", _prof(communities=frozenset({"comm-a"}))).status
        is PolicyStatus.NO_APPROVED_POLICY
    )


def test_proposals_cannot_arrive_signed_and_ids_must_be_registered() -> None:
    book, _ = _book()
    with pytest.raises(PolicyError, match="unsigned"):
        book.propose(_pol(review_state=ReviewState.SOURCE_VERIFIED))
    with pytest.raises(PolicyError, match="unregistered"):
        book.propose(_pol(primary=frozenset({"made-up"})))


def test_approved_policy_resolves_for_matching_community_and_carries_caveat() -> None:
    book, d = _book()
    _approved(
        book, d, _pol(interpretive=frozenset({"synth-b"}), exceptions=("synthetic exception",))
    )
    r = book.resolve("t1", _prof(communities=frozenset({"comm-a"})))
    assert r.status is PolicyStatus.RESOLVED
    assert r.primary == {"synth-a"} and r.interpretive == {"synth-b"} and r.check_minhag
    assert r.exceptions == ("synthetic exception",)
    assert "does not exempt interpretive authorities" in r.caveat


def test_other_community_or_silent_profile_is_not_resolved() -> None:
    book, d = _book()
    _approved(book, d)
    assert (
        book.resolve("t1", _prof(communities=frozenset({"comm-z"}))).status
        is PolicyStatus.NO_APPROVED_POLICY
    )
    assert (
        book.resolve("t1", _prof(traditions=frozenset({"sephardic"}))).status
        is PolicyStatus.NEEDS_PROFILE
    )
    assert book.resolve("t1", _prof()).status is PolicyStatus.NEEDS_PROFILE


def test_declared_authority_anchor_and_tradition_narrowing() -> None:
    book, d = _book()
    _approved(
        book,
        d,
        _pol(
            communities=frozenset(),
            declared_authorities=frozenset({"synth-c"}),
            traditions=frozenset({TraditionCategory.SYRIAN}),
        ),
    )
    ok = _prof(authorities=frozenset({"synth-c"}), traditions=frozenset({"syrian"}))
    wrong_trad = _prof(authorities=frozenset({"synth-c"}), traditions=frozenset({"ashkenazi"}))
    no_trad = _prof(authorities=frozenset({"synth-c"}))
    assert book.resolve("t1", ok).status is PolicyStatus.RESOLVED
    assert book.resolve("t1", wrong_trad).status is PolicyStatus.NO_APPROVED_POLICY
    assert book.resolve("t1", no_trad).status is PolicyStatus.NEEDS_PROFILE


def test_two_matching_approved_policies_conflict() -> None:
    book, d = _book()
    key = enroll(d, "human/synthetic-1", topics=frozenset({"t1"}))
    for pid in ("p1", "p2"):
        p = book.propose(_pol(pid))
        book.approve(pid, 1, "human/synthetic-1", key.sign(policy_signing_payload(p)))
    assert (
        book.resolve("t1", _prof(communities=frozenset({"comm-a"}))).status is PolicyStatus.CONFLICT
    )


def test_consult_order_is_only_what_the_reviewer_signed() -> None:
    with pytest.raises(ValueError, match="consult_order"):
        _pol(consult_order=("synth-b",))  # not named in the policy
    book, d = _book()
    _approved(
        book, d, _pol(interpretive=frozenset({"synth-b"}), consult_order=("synth-a", "synth-b"))
    )
    r = book.resolve("t1", _prof(communities=frozenset({"comm-a"})))
    assert r.consult_order == ("synth-a", "synth-b")


def test_signature_must_match_content_and_reviewer_must_be_authorised_human() -> None:
    book, d = _book()
    p = book.propose(_pol())
    k_ok = enroll(d, "human/ok", topics=frozenset({"t1"}))
    k_off = enroll(d, "human/off-topic", topics=frozenset({"other"}))
    with pytest.raises(Exception, match="model identity"):
        enroll(d, "model/x", topics=frozenset({"t1"}))  # refused at enrolment
    k_model = ReviewerKey.generate()
    payload = policy_signing_payload(p)
    with pytest.raises(PolicyError, match="signature"):
        book.approve("p1", 1, "human/ok", k_ok.sign(b"something else"))
    with pytest.raises(PolicyError, match="authorised"):
        book.approve("p1", 1, "human/off-topic", k_off.sign(payload))
    with pytest.raises(PolicyError, match="model"):
        book.approve("p1", 1, "model/x", k_model.sign(payload))


def test_new_approved_version_retires_old_and_revocation_or_key_revocation_removes_it() -> None:
    book, d = _book()
    key = enroll(d, "human/synthetic-1", topics=frozenset({"t1"}))
    p1 = book.propose(_pol())
    book.approve("p1", 1, "human/synthetic-1", key.sign(policy_signing_payload(p1)))
    p2 = book.propose(_pol(version=2, supersedes=1, primary=frozenset({"synth-b"})))
    prof = _prof(communities=frozenset({"comm-a"}))
    assert book.resolve("t1", prof).primary == {"synth-a"}  # v2 not yet approved
    book.approve("p1", 2, "human/synthetic-1", key.sign(policy_signing_payload(p2)))
    assert book.resolve("t1", prof).primary == {"synth-b"}
    book.revoke("p1", 2, "human/synthetic-1")
    # v1 stays retired by the (now revoked) newer approval? No: revoked versions do not retire.
    d.revoke_key("human/synthetic-1", reason="test")
    assert book.resolve("t1", prof).status is PolicyStatus.NO_APPROVED_POLICY


def test_persistence_roundtrip_and_tamper_detection(tmp_path: Path) -> None:
    path = tmp_path / "policies.jsonl"
    book, d = _book(path)
    _approved(book, d)
    again = PolicyBook(d, _reg(), store_path=path)
    prof = _prof(communities=frozenset({"comm-a"}))
    assert again.resolve("t1", prof).status is PolicyStatus.RESOLVED
    path.write_text(path.read_text().replace("synth-a", "synth-b"))
    tampered = PolicyBook(d, _reg(), store_path=path)
    assert tampered.resolve("t1", prof).status is PolicyStatus.NO_APPROVED_POLICY
