"""Torah Intelligence Graph (Phase 2, section 4).

A text-level graph of sources and their relationships. It separates IMPORTED STRUCTURAL
facts (e.g. "this text is catalogued as a commentary on that verse") from SUBSTANTIVE
INTERPRETIVE claims (e.g. "X disagrees with Y", "Z qualifies W under condition C"). Only a
qualified HUMAN reviewer's Ed25519 signature can make a substantive edge ``RABBINIC_APPROVED``;
models may *propose* edges, which stay ``PROPOSED`` and are never used as support.
"""

from myrabbi.graph.graph import GraphError, TorahGraph
from myrabbi.graph.importer import import_structural_links
from myrabbi.graph.model import (
    STRUCTURAL_KINDS,
    Edge,
    EdgeKind,
    Node,
    NodeKind,
    Origin,
    SupportRef,
    edge_signing_payload,
)

__all__ = [
    "STRUCTURAL_KINDS",
    "Edge",
    "EdgeKind",
    "GraphError",
    "Node",
    "NodeKind",
    "Origin",
    "SupportRef",
    "TorahGraph",
    "edge_signing_payload",
    "import_structural_links",
]
