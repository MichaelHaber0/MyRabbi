"""In-memory graph with append-only JSONL persistence and human-only approval.

Rules enforced here (each has a test):

* Edge records are immutable; a change is a new *version*. Nothing is overwritten.
* ``RABBINIC_APPROVED`` is reachable only through :meth:`TorahGraph.approve`, which needs an
  enrolled, un-revoked, topic-authorised, non-model reviewer's valid Ed25519 signature over the
  edge's exact content. A model-proposed edge keeps ``origin=proposed-by-model`` forever.
* Whether an edge counts as approved is recomputed at READ time (:meth:`effective_state`), so a
  revoked reviewer key, a tampered record or an unverifiable signature silently downgrades the
  edge (fail closed) instead of leaving a stale approval in force.
* Queries return recorded edges only; an empty answer means "none recorded", never "none exist".
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from myrabbi.authority.states import ReviewState
from myrabbi.errors import FailClosedError
from myrabbi.graph.model import (
    STRUCTURAL_KINDS,
    Edge,
    EdgeKind,
    Node,
    Origin,
    edge_signing_payload,
)
from myrabbi.reviewed.directory import ReviewerDirectory

_MODEL_ID_PREFIXES = ("model/", "ai/", "llm/", "bot/")
_REVOKE_DOMAIN = "myrabbi/graph-revoke/v1"


class GraphError(FailClosedError):
    """A graph invariant was violated."""


def revoke_payload(edge_id: str, version: int, reason: str) -> bytes:
    return f"{_REVOKE_DOMAIN}\n{edge_id}\n{version}\n{reason}".encode()


class TorahGraph:
    def __init__(self, directory: ReviewerDirectory, *, store_path: Path | None = None) -> None:
        self._dir = directory
        self._nodes: dict[str, Node] = {}
        self._edges: dict[str, list[Edge]] = {}  # edge_id -> versions in order
        self._path = store_path
        if store_path is not None and store_path.exists():
            self._load(store_path)

    # ---- nodes --------------------------------------------------------------------------

    def add_node(self, node: Node) -> None:
        old = self._nodes.get(node.node_id)
        if old is not None and old != node:
            raise GraphError("node already exists with different content")
        if old is None:
            self._nodes[node.node_id] = node
            self._append({"node": node.model_dump(mode="json")})

    def node(self, node_id: str) -> Node | None:
        return self._nodes.get(node_id)

    def nodes(self) -> list[Node]:
        return sorted(self._nodes.values(), key=lambda n: n.node_id)

    # ---- edges: writes --------------------------------------------------------------------

    def add_edge(self, edge: Edge) -> Edge:
        """Add a NEW edge (version 1). Approval cannot be smuggled in through this door."""
        if edge.edge_id in self._edges:
            raise GraphError("edge ids are immutable; use approve/revoke/supersede for changes")
        if edge.version != 1:
            raise GraphError("a new edge must be version 1")
        if edge.review_state not in (ReviewState.UNVERIFIED, ReviewState.RABBINIC_REVIEW_REQUIRED):
            raise GraphError("new edges start UNVERIFIED or RABBINIC_REVIEW_REQUIRED")
        if edge.reviewer_id or edge.reviewer_signature:
            raise GraphError("new edges carry no reviewer; reviewers act through approve()")
        self._check_endpoints(edge)
        self._edges[edge.edge_id] = [edge]
        self._append({"edge": edge.model_dump(mode="json")})
        return edge

    def source_verify(self, edge_id: str, resolve_sha256: Callable[[str, str], str | None]) -> Edge:
        """Mark an edge SOURCE_VERIFIED when every support slice hash matches the live corpus.
        This says "the cited text exists and is quoted exactly" - NOT that the claim is right."""
        cur = self._latest(edge_id)
        if cur.review_state in (ReviewState.RABBINIC_APPROVED, ReviewState.SUPERSEDED):
            raise GraphError("cannot source-verify an approved or superseded edge")
        for s in cur.support:
            if resolve_sha256(s.ref, s.version_title) != s.slice_sha256:
                raise GraphError(f"support does not match the corpus: {s.ref}")
        return self._advance(cur, review_state=ReviewState.SOURCE_VERIFIED)

    def request_review(self, edge_id: str) -> Edge:
        cur = self._latest(edge_id)
        if cur.review_state is ReviewState.RABBINIC_APPROVED:
            raise GraphError("already approved")
        return self._advance(cur, review_state=ReviewState.RABBINIC_REVIEW_REQUIRED)

    def approve(self, edge_id: str, reviewer_id: str, signature: str) -> Edge:
        """The ONLY way to RABBINIC_APPROVED. ``signature`` signs edge_signing_payload(edge)."""
        cur = self._latest(edge_id)
        if cur.origin is Origin.IMPORTED_STRUCTURAL:
            raise GraphError("structural imports are not approvable as rulings")
        if reviewer_id.lower().startswith(_MODEL_ID_PREFIXES):
            raise GraphError("a model identity cannot approve")
        topic = cur.topic or "general"
        if not self._dir.authorized_for(reviewer_id, topic):
            raise GraphError("reviewer is not enrolled/authorised for this topic (or is revoked)")
        if not self._dir.verify(reviewer_id, edge_signing_payload(cur), signature):
            raise GraphError("reviewer signature invalid")
        return self._advance(
            cur,
            review_state=ReviewState.RABBINIC_APPROVED,
            reviewer_id=reviewer_id,
            reviewer_signature=signature,
        )

    def dispute(self, edge_id: str, note: str = "") -> Edge:
        """Flag an edge as disputed (any caller may flag; flagging only ever REMOVES support)."""
        cur = self._latest(edge_id)
        return self._advance(
            cur,
            review_state=ReviewState.DISPUTED,
            reviewer_id=None,
            reviewer_signature=None,
            note=note[:300],
        )

    def revoke(self, edge_id: str, reviewer_id: str, reason: str, signature: str) -> Edge:
        cur = self._latest(edge_id)
        if not self._dir.can_revoke(reviewer_id):
            raise GraphError("reviewer may not revoke")
        if not self._dir.verify(
            reviewer_id, revoke_payload(edge_id, cur.version, reason), signature
        ):
            raise GraphError("revocation signature invalid")
        return self._advance(
            cur,
            review_state=ReviewState.SUPERSEDED,
            reviewer_id=None,
            reviewer_signature=None,
            note=f"revoked: {reason[:200]}",
        )

    # ---- edges: reads ---------------------------------------------------------------------

    def current(self, edge_id: str) -> Edge | None:
        v = self._edges.get(edge_id)
        return v[-1] if v else None

    def history(self, edge_id: str) -> list[Edge]:
        return list(self._edges.get(edge_id, []))

    def effective_state(self, edge: Edge) -> ReviewState:
        """The state that may be relied on NOW (approval re-verified against the directory)."""
        if edge.review_state is not ReviewState.RABBINIC_APPROVED:
            return edge.review_state
        rid, sig = edge.reviewer_id, edge.reviewer_signature
        if (
            rid is None
            or sig is None
            or edge.origin is Origin.IMPORTED_STRUCTURAL
            or rid.lower().startswith(_MODEL_ID_PREFIXES)
            or not self._dir.authorized_for(rid, edge.topic or "general")
            or not self._dir.verify(rid, edge_signing_payload(edge), sig)
        ):
            return ReviewState.RABBINIC_REVIEW_REQUIRED
        return ReviewState.RABBINIC_APPROVED

    def edges(
        self,
        *,
        node: str | None = None,
        kind: EdgeKind | None = None,
        approved_only: bool = False,
        include_superseded: bool = False,
    ) -> list[Edge]:
        out: list[Edge] = []
        for versions in self._edges.values():
            e = versions[-1]
            state = self.effective_state(e)
            if state is ReviewState.SUPERSEDED and not include_superseded:
                continue
            if approved_only and state is not ReviewState.RABBINIC_APPROVED:
                continue
            if kind is not None and e.kind is not kind:
                continue
            if node is not None and node not in (e.src, e.dst):
                continue
            out.append(e)
        return sorted(out, key=lambda e: e.edge_id)  # id order - NOT a ranking

    def practical_support(self, node: str, *, community: str | None = None) -> list[Edge]:
        """Edges that may support a practical statement: approved by a currently valid human
        reviewer, substantive (not structural), and applicable to ``community`` if scoped."""
        return [
            e
            for e in self.edges(node=node, approved_only=True)
            if e.kind not in STRUCTURAL_KINDS and (e.community in (None, community))
        ]

    def perspectives(self, node: str) -> dict[str, list[tuple[str, str]]]:
        """Group recorded edges at ``node`` by kind, each tagged with its effective state.
        Used for "show different opinions". Not a ranking; absence != non-existence."""
        out: dict[str, list[tuple[str, str]]] = {}
        for e in self.edges(node=node):
            other = e.dst if e.src == node else e.src
            out.setdefault(e.kind.value, []).append((other, self.effective_state(e).value))
        return out

    # ---- internals ------------------------------------------------------------------------

    def _check_endpoints(self, edge: Edge) -> None:
        for end in (edge.src, edge.dst):
            if end not in self._nodes:
                raise GraphError(f"unknown node {end!r}")
        if edge.src == edge.dst:
            raise GraphError("self-edges are not allowed")

    def _latest(self, edge_id: str) -> Edge:
        cur = self.current(edge_id)
        if cur is None:
            raise GraphError("unknown edge")
        if cur.review_state is ReviewState.SUPERSEDED:
            raise GraphError("edge is revoked/superseded")
        return cur

    def _advance(self, cur: Edge, **changes: object) -> Edge:
        new = Edge.model_validate({**cur.model_dump(), **changes, "version": cur.version + 1})
        self._edges[cur.edge_id].append(new)
        self._append({"edge": new.model_dump(mode="json")})
        return new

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
            if "node" in rec:
                n = Node.model_validate(rec["node"])
                self._nodes[n.node_id] = n
            elif "edge" in rec:
                e = Edge.model_validate(rec["edge"])
                versions = self._edges.setdefault(e.edge_id, [])
                if e.version != len(versions) + 1:
                    raise GraphError("edge history is not contiguous (file tampered?)")
                versions.append(e)  # approval is re-verified lazily by effective_state()
            else:
                raise GraphError("unknown record type in graph store")
