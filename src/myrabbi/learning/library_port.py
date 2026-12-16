"""``SourcePort`` over the real library (read-only).

Wraps a ``Retriever`` and its ``LibraryStore``. Only SELECTs and existing read methods are used:
``Retriever.lookup_ref`` (never returns RIGHTS_HOLD editions), ``LibraryStore.get`` (a held
edition presents an unrecognised licence, which the gate refuses), ``Retriever.context_window``
and one SELECT on the ``relationships`` table. Tested only against a synthetic mini database.
"""

from __future__ import annotations

from myrabbi.learning.port import CommentaryRef, EditionInfo, Neighbours
from myrabbi.library.store import LibraryStore
from myrabbi.retrieval.engine import Retriever
from myrabbi.sources.license import LicensePolicy
from myrabbi.sources.models import SourceSegment


class LibrarySourcePort:
    def __init__(self, retriever: Retriever, store: LibraryStore) -> None:
        self._ret = retriever
        self._store = store

    @property
    def policy(self) -> LicensePolicy:
        return self._store.policy

    def editions(self, ref: str) -> tuple[EditionInfo, ...]:
        seen: dict[str, EditionInfo] = {}
        for h in self._ret.lookup_ref(ref):
            if h.language in ("he", "arc", "en"):
                seen.setdefault(
                    h.version_title,
                    EditionInfo(
                        version_title=h.version_title,
                        language=h.language,
                        license=h.license,
                    ),
                )
        return tuple(seen[k] for k in sorted(seen))

    def fetch(self, ref: str, version_title: str) -> SourceSegment | None:
        return self._store.get(ref, version_title)

    def neighbours(self, ref: str, version_title: str) -> Neighbours:
        hits = [h for h in self._ret.lookup_ref(ref) if h.version_title == version_title]
        if len(hits) != 1:  # none, or two works share the edition title: do not guess
            return Neighbours()
        window = self._ret.context_window(hits[0], before=1, after=1)
        refs = [w.ref for w in window if w.edition_id == hits[0].edition_id]
        if ref not in refs:
            return Neighbours()
        i = refs.index(ref)
        return Neighbours(
            previous=refs[i - 1] if i > 0 else None,
            next=refs[i + 1] if i + 1 < len(refs) else None,
        )

    def commentary_refs(self, ref: str) -> tuple[CommentaryRef, ...]:
        rows = (
            self._store.raw()
            .execute(
                "SELECT ref_a FROM relationships "
                "WHERE ref_b=? AND kind='commentary' ORDER BY ref_a",
                (ref,),
            )
            .fetchall()
        )
        out: list[CommentaryRef] = []
        for (other,) in rows:
            for h in self._ret.lookup_ref(other):
                out.append(
                    CommentaryRef(
                        ref=h.ref,
                        work_id=h.work_id,
                        version_title=h.version_title,
                        license=h.license,
                    )
                )
        return tuple(out)
