"""Turn a Sefaria-Export version file (+ its schema) into ``(ref, section_ref, text)`` rows.

Canonical MyRabbi refs: ``<Title>[, <Node>...] <a>:<b>[:<c>]`` with Talmud pages as
``2a``. They are generated deterministically from the index schema; anything the builder
cannot map exactly (unknown node/shape) raises ``UnsupportedShape`` and that edition is
reported as *not ingested* rather than guessed.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from myrabbi.errors import FailClosedError


class UnsupportedShape(FailClosedError):
    """The text/schema shape is not understood; the edition is skipped, never guessed."""


def _address(addr_type: str, index: int) -> str:
    if addr_type == "Talmud":
        daf, side = divmod(index, 2)
        return f"{daf + 1}{'ab'[side]}"
    return str(index + 1)


def _walk(
    text: Any, depth: int, addr_types: list[str], prefix: tuple[str, ...]
) -> Iterator[tuple[tuple[str, ...], str]]:
    if depth == 0:
        if isinstance(text, str):
            yield prefix, text
        elif text not in (None, [], ""):
            raise UnsupportedShape(f"expected string at leaf, got {type(text).__name__}")
        return
    if isinstance(text, str):
        # a string where a list is expected: depth mismatch; only accept at the last level
        raise UnsupportedShape("string found above leaf depth")
    if text is None:
        return
    if isinstance(text, dict):
        raise UnsupportedShape("dict inside jagged array")
    if not isinstance(text, list):
        raise UnsupportedShape(f"unexpected {type(text).__name__}")
    level = len(addr_types) - depth
    for i, child in enumerate(text):
        if child in (None, "", []):
            continue
        yield from _walk(child, depth - 1, addr_types, (*prefix, _address(addr_types[level], i)))


def _join(title: str, parts: tuple[str, ...]) -> str:
    return f"{title} {':'.join(parts)}" if parts else title


def _rows(text: Any, node: dict[str, Any], title: str) -> Iterator[tuple[str, str, str]]:
    node_type = node.get("nodeType")
    if node_type == "JaggedArrayNode":
        depth = int(node["depth"])
        addr = [str(a) for a in node["addressTypes"]]
        if len(addr) != depth:
            raise UnsupportedShape("addressTypes/depth mismatch")
        for parts, leaf in _walk(text, depth, addr, ()):
            if not leaf.strip():
                continue
            section = _join(title, parts[:-1]) if depth > 1 else title
            yield _join(title, parts), section, leaf
        return
    if node_type in (None, "SchemaNode") and "nodes" in node:
        if not isinstance(text, dict):
            raise UnsupportedShape("complex schema but text is not keyed by node")
        for child in node["nodes"]:
            key = "" if child.get("default") else str(child.get("key") or child.get("title", ""))
            sub = text.get(key)
            if sub is None:
                continue
            child_title = title if key == "" else f"{title}, {key}"
            yield from _rows(sub, child, child_title)
        return
    raise UnsupportedShape(f"unsupported node type {node_type!r}")


def rows_from_version(
    version_json: dict[str, Any], schema_json: dict[str, Any]
) -> list[tuple[str, str, str]]:
    """``[(ref, section_ref, text)]`` in document order. Raises ``UnsupportedShape``."""
    title = str(version_json["title"])
    if str(schema_json.get("title")) != title:
        raise UnsupportedShape("schema title does not match version title")
    node = schema_json["schema"]
    text = version_json["text"]
    out = list(_rows(text, node, title))
    if not out:
        raise UnsupportedShape("no non-empty segments")
    return out
