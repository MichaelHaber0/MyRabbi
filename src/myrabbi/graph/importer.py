"""Structural import: catalogue links -> STRUCTURAL edges only.

The importer never invents meaning. It needs the caller to say which side of a catalogued link
is the commentary and which the base text (``orient``); when that is unknown the link is
SKIPPED (counted), not guessed. Imported edges are ``IMPORTED_STRUCTURAL`` and at most
``SOURCE_VERIFIED`` - they can never be approved as rulings.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from myrabbi.authority.states import ReviewState
from myrabbi.graph.graph import GraphError, TorahGraph
from myrabbi.graph.model import Edge, EdgeKind, Node, NodeKind, Origin, SupportRef

# (ref, version_title) -> sha256 of the stored slice, or None when absent from the corpus
Resolver = Callable[[str, str], str | None]
# (ref_a, ref_b) -> (commentator_ref, base_ref) or None when direction is not established
Orient = Callable[[str, str], tuple[str, str] | None]


@dataclass(frozen=True, slots=True)
class ImportReport:
    imported: int
    skipped_unoriented: int
    skipped_missing_text: int
    skipped_other_kind: int


def _node_id(ref: str) -> str:
    return "ref:" + ref


def import_structural_links(
    graph: TorahGraph,
    links: Iterable[tuple[str, str, str]],
    *,
    resolve: Resolver,
    orient: Orient,
    version_title: Callable[[str], str | None],
    node_kind: Callable[[str], NodeKind] = lambda _ref: NodeKind.OTHER,
    importer: str = "structural-links-v1",
) -> ImportReport:
    imported = unoriented = missing = other = 0
    for ref_a, ref_b, kind in links:
        if kind != "commentary":
            other += 1
            continue
        pair = orient(ref_a, ref_b)
        if pair is None:
            unoriented += 1
            continue
        comm, base = pair
        support: list[SupportRef] = []
        for ref in (comm, base):
            vt = version_title(ref)
            sha = resolve(ref, vt) if vt else None
            if not vt or not sha:
                break
            support.append(SupportRef(ref=ref, version_title=vt, slice_sha256=sha))
        else:
            for ref in (comm, base):
                graph.add_node(Node(node_id=_node_id(ref), kind=node_kind(ref), ref=ref))
            eid = "imp:" + hashlib.sha256(f"comments_on|{comm}|{base}".encode()).hexdigest()[:16]
            if graph.current(eid) is None:
                try:
                    graph.add_edge(
                        Edge(
                            edge_id=eid,
                            kind=EdgeKind.COMMENTS_ON,
                            src=_node_id(comm),
                            dst=_node_id(base),
                            origin=Origin.IMPORTED_STRUCTURAL,
                            origin_detail=importer,
                            support=tuple(support),
                            review_state=ReviewState.UNVERIFIED,
                        )
                    )
                    graph.source_verify(eid, resolve)
                except GraphError:
                    missing += 1
                    continue
            imported += 1
            continue
        missing += 1
    return ImportReport(imported, unoriented, missing, other)
