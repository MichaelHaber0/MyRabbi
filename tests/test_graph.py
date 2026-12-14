"""Torah Intelligence Graph: structural vs substantive, human-only approval, fail-closed reads."""

from __future__ import annotations

from pathlib import Path

import pytest

from myrabbi.authority.states import ReviewState
from myrabbi.graph import (
    Edge,
    EdgeKind,
    GraphError,
    Node,
    NodeKind,
    Origin,
    SupportRef,
    TorahGraph,
    edge_signing_payload,
    import_structural_links,
)
from myrabbi.graph.graph import revoke_payload
from myrabbi.reviewed import ReviewerDirectory, ReviewerKey
from tests.reviewed_helpers import enroll

SHA = "a" * 64
SUP = (SupportRef(ref="Synthetic 1:1", version_title="Synthetic Edition", slice_sha256=SHA),)


def _graph(
    tmp: Path | None = None, *, production: bool = False
) -> tuple[TorahGraph, ReviewerDirectory]:
    d = ReviewerDirectory(production=production)
    g = TorahGraph(d, store_path=tmp)
    for nid, kind in (
        ("v1", NodeKind.VERSE),
        ("c1", NodeKind.RISHON),
        ("c2", NodeKind.ACHARON),
        ("comm", NodeKind.COMMUNITY_PRACTICE),
    ):
        g.add_node(Node(node_id=nid, kind=kind, ref=f"Synthetic {nid}"))
    return g, d


def _edge(eid: str = "e1", kind: EdgeKind = EdgeKind.DISAGREES_WITH, **kw: object) -> Edge:
    base: dict[str, object] = {
        "edge_id": eid,
        "kind": kind,
        "src": "c1",
        "dst": "c2",
        "origin": Origin.PROPOSED_BY_MODEL,
        "support": SUP,
        "topic": "synthetic-topic",
    }
    base.update(kw)
    return Edge.model_validate(base)


def test_import_cannot_assert_substantive_kinds() -> None:
    with pytest.raises(ValueError, match="structural"):
        _edge(kind=EdgeKind.DISAGREES_WITH, origin=Origin.IMPORTED_STRUCTURAL)


def test_structural_import_cannot_be_rabbinic_approved() -> None:
    with pytest.raises(ValueError, match="at most SOURCE_VERIFIED"):
        _edge(
            kind=EdgeKind.COMMENTS_ON,
            origin=Origin.IMPORTED_STRUCTURAL,
            review_state=ReviewState.RABBINIC_APPROVED,
            reviewer_id="r",
            reviewer_signature="s",
        )


def test_conditional_edges_need_a_condition_and_custom_edges_a_community() -> None:
    with pytest.raises(ValueError, match="condition"):
        _edge(kind=EdgeKind.EXCEPTION_TO)
    with pytest.raises(ValueError, match="community"):
        _edge(kind=EdgeKind.ACCEPTED_BY_COMMUNITY)
    assert _edge(kind=EdgeKind.EXCEPTION_TO, condition="synthetic condition")


def test_edges_have_no_weight_or_rank_fields() -> None:
    with pytest.raises(ValueError, match="extra"):
        Edge.model_validate({**_edge().model_dump(), "weight": 0.9})


def test_new_edge_cannot_arrive_pre_approved_or_pre_signed() -> None:
    g, _ = _graph()
    with pytest.raises(GraphError):
        g.add_edge(_edge(reviewer_id="r1", reviewer_signature="x"))
    with pytest.raises(GraphError):
        g.add_edge(_edge(review_state=ReviewState.SOURCE_VERIFIED))


def test_unknown_endpoint_and_self_edge_refused() -> None:
    g, _ = _graph()
    with pytest.raises(GraphError, match="unknown node"):
        g.add_edge(_edge(dst="nope"))
    with pytest.raises(GraphError, match="self"):
        g.add_edge(_edge(dst="c1"))


def test_model_proposed_edge_is_never_practical_support() -> None:
    g, _ = _graph()
    g.add_edge(_edge())
    assert g.practical_support("c1") == []
    assert g.edges(node="c1", approved_only=True) == []
    assert g.edges(node="c1")  # visible as a (UNVERIFIED) research hint only


def test_human_approval_roundtrip_and_payload_binding() -> None:
    g, d = _graph()
    key = enroll(d, "human/synthetic-1")
    e = g.add_edge(_edge())
    sig = key.sign(edge_signing_payload(e))
    approved = g.approve("e1", "human/synthetic-1", sig)
    assert approved.review_state is ReviewState.RABBINIC_APPROVED and approved.version == 2
    assert approved.origin is Origin.PROPOSED_BY_MODEL  # provenance is never rewritten
    assert [x.edge_id for x in g.practical_support("c1")] == ["e1"]
    assert len(g.history("e1")) == 2


def test_signature_over_a_different_edge_is_refused() -> None:
    g, d = _graph()
    key = enroll(d, "human/synthetic-1")
    g.add_edge(_edge("e1"))
    other = g.add_edge(_edge("e2", dst="c2", condition="", kind=EdgeKind.AGREES_WITH))
    with pytest.raises(GraphError, match="signature"):
        g.approve("e1", "human/synthetic-1", key.sign(edge_signing_payload(other)))


def test_model_identity_and_unenrolled_and_wrong_topic_cannot_approve() -> None:
    g, d = _graph()
    e = g.add_edge(_edge())
    with pytest.raises(Exception, match="model identity"):
        enroll(d, "model/qwen")  # refused at enrolment (Phase 2 bench V1 finding)
    k_model = ReviewerKey.generate()  # a model-held key: never enrolled, never authorised
    k_topic = enroll(d, "human/other-topic", topics=frozenset({"different"}))
    stranger = enroll(ReviewerDirectory(production=False), "human/stranger")
    payload = edge_signing_payload(e)
    for rid, key in (
        ("model/qwen", k_model),
        ("human/other-topic", k_topic),
        ("human/stranger", stranger),
    ):
        with pytest.raises(GraphError):
            g.approve("e1", rid, key.sign(payload))
    assert g.practical_support("c1") == []


def test_structural_import_edge_cannot_be_approved_via_approve() -> None:
    g, d = _graph()
    key = enroll(d, "human/synthetic-1")
    e = g.add_edge(_edge(kind=EdgeKind.COMMENTS_ON, origin=Origin.IMPORTED_STRUCTURAL))
    with pytest.raises(GraphError, match="structural"):
        g.approve("e1", "human/synthetic-1", key.sign(edge_signing_payload(e)))


def test_structural_edges_never_support_practical_statements() -> None:
    g, _ = _graph()
    g.add_edge(_edge(kind=EdgeKind.COMMENTS_ON, origin=Origin.PROPOSED_BY_HUMAN))
    assert g.practical_support("c1") == []


def test_reviewer_key_revocation_downgrades_approval_at_read_time() -> None:
    g, d = _graph()
    key = enroll(d, "human/synthetic-1")
    e = g.add_edge(_edge())
    g.approve("e1", "human/synthetic-1", key.sign(edge_signing_payload(e)))
    assert g.practical_support("c1")
    d.revoke_key("human/synthetic-1", reason="key compromised")
    assert g.practical_support("c1") == []
    cur = g.current("e1")
    assert cur is not None and g.effective_state(cur) is ReviewState.RABBINIC_REVIEW_REQUIRED


def test_edge_revocation_requires_valid_signature_and_removes_edge() -> None:
    g, d = _graph()
    key = enroll(d, "human/synthetic-1")
    e = g.add_edge(_edge())
    g.approve("e1", "human/synthetic-1", key.sign(edge_signing_payload(e)))
    with pytest.raises(GraphError, match="signature"):
        g.revoke("e1", "human/synthetic-1", "mistake", "bogus")
    ver = g.current("e1").version  # type: ignore[union-attr]
    g.revoke("e1", "human/synthetic-1", "mistake", key.sign(revoke_payload("e1", ver, "mistake")))
    assert g.practical_support("c1") == []
    assert g.edges(node="c1") == []
    assert g.edges(node="c1", include_superseded=True)
    with pytest.raises(GraphError, match="revoked"):
        g.dispute("e1")


def test_dispute_only_removes_support() -> None:
    g, d = _graph()
    key = enroll(d, "human/synthetic-1")
    e = g.add_edge(_edge())
    g.approve("e1", "human/synthetic-1", key.sign(edge_signing_payload(e)))
    g.dispute("e1", "reviewer B disagrees")
    assert g.practical_support("c1") == []
    cur = g.current("e1")
    assert cur is not None and cur.reviewer_id is None


def test_source_verify_needs_matching_hashes() -> None:
    g, _ = _graph()
    g.add_edge(_edge())
    with pytest.raises(GraphError, match="corpus"):
        g.source_verify("e1", lambda r, v: "b" * 64)
    out = g.source_verify("e1", lambda r, v: SHA)
    assert out.review_state is ReviewState.SOURCE_VERIFIED
    assert g.practical_support("c1") == []  # source-verified is still not a ruling


def test_perspectives_lists_recorded_edges_with_state_labels() -> None:
    g, _ = _graph()
    g.add_edge(_edge("e1", EdgeKind.DISAGREES_WITH))
    g.add_edge(_edge("e2", EdgeKind.AGREES_WITH, src="c2", dst="c1"))
    p = g.perspectives("c1")
    assert p["disagrees_with"] == [("c2", "UNVERIFIED")]
    assert p["agrees_with"] == [("c2", "UNVERIFIED")]
    assert g.perspectives("v1") == {}  # nothing recorded != nothing exists


def test_community_scoped_edges_do_not_leak_to_other_communities() -> None:
    g, d = _graph()
    key = enroll(d, "human/synthetic-1")
    e = g.add_edge(_edge(kind=EdgeKind.ACCEPTED_BY_COMMUNITY, community="comm-a", dst="comm"))
    g.approve("e1", "human/synthetic-1", key.sign(edge_signing_payload(e)))
    assert g.practical_support("c1", community="comm-a")
    assert g.practical_support("c1", community="comm-b") == []
    assert g.practical_support("c1") == []  # no community given: scoped edge is not general


def test_persistence_roundtrip_and_reverification(tmp_path: Path) -> None:
    p = tmp_path / "g.jsonl"
    g, d = _graph(p)
    key = enroll(d, "human/synthetic-1")
    e = g.add_edge(_edge())
    g.approve("e1", "human/synthetic-1", key.sign(edge_signing_payload(e)))
    g2 = TorahGraph(d, store_path=p)
    assert [x.edge_id for x in g2.practical_support("c1")] == ["e1"]
    # tamper: change the support hash of the approved version -> approval no longer verifies
    lines = p.read_text().splitlines()
    lines[-1] = lines[-1].replace(SHA, "c" * 64)
    p.write_text("\n".join(lines) + "\n")
    g3 = TorahGraph(d, store_path=p)
    assert g3.practical_support("c1") == []


def test_non_contiguous_history_refused(tmp_path: Path) -> None:
    p = tmp_path / "g.jsonl"
    g, d = _graph(p)
    g.add_edge(_edge())
    g.dispute("e1")
    lines = p.read_text().splitlines()
    del lines[-2]  # drop version 1 of the edge
    p.write_text("\n".join(lines) + "\n")
    with pytest.raises(GraphError, match="contiguous"):
        TorahGraph(d, store_path=p)


def test_production_refuses_synthetic_approver() -> None:
    d = ReviewerDirectory(production=True)
    g = TorahGraph(d)
    for nid in ("c1", "c2"):
        g.add_node(Node(node_id=nid, kind=NodeKind.RISHON))
    with pytest.raises(Exception, match="production"):
        enroll(d, "human/synthetic-1")  # synthetic enrolment itself is refused
    assert g.practical_support("c1") == []


# ---- structural importer ----------------------------------------------------------------------


def _resolve(ref: str, vt: str) -> str | None:
    return SHA if ref != "Missing 1" else None


def test_importer_creates_only_structural_source_verified_edges() -> None:
    g, _d = _graph()
    links = [
        ("Rashi on Genesis 1:1", "Genesis 1:1", "commentary"),
        ("Genesis 1:2", "Genesis 1:1", "quotation"),  # other kind: skipped
        ("Unknown A 1", "Unknown B 1", "commentary"),  # direction unknown: skipped
        ("Missing 1", "Genesis 1:1", "commentary"),  # not in corpus: skipped
    ]

    def orient(a: str, b: str) -> tuple[str, str] | None:
        if a.startswith("Rashi") or a == "Missing 1":
            return a, b
        return None

    rep = import_structural_links(
        g, links, resolve=_resolve, orient=orient, version_title=lambda r: "Synthetic Edition"
    )
    assert (
        rep.imported,
        rep.skipped_other_kind,
        rep.skipped_unoriented,
        rep.skipped_missing_text,
    ) == (1, 1, 1, 1)
    [e] = g.edges(kind=EdgeKind.COMMENTS_ON)
    assert e.origin is Origin.IMPORTED_STRUCTURAL
    assert e.review_state is ReviewState.SOURCE_VERIFIED
    assert e.src == "ref:Rashi on Genesis 1:1" and e.dst == "ref:Genesis 1:1"
    assert g.practical_support("ref:Genesis 1:1") == []
    # re-import is idempotent
    import_structural_links(
        g, links, resolve=_resolve, orient=orient, version_title=lambda r: "Synthetic Edition"
    )
    assert len(g.edges(kind=EdgeKind.COMMENTS_ON)) == 1
