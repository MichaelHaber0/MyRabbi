"""Persistent inbound de-duplication (webhook retries are routine on WhatsApp providers).

Semantics: *at-most-once*. ``claim`` is atomic; a message id is processed once, ever.
If the process dies after claiming but before replying, the user is not answered
automatically (they can re-ask). We prefer that to double-answering a religious question.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path


class InboundDeduper:
    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute("CREATE TABLE IF NOT EXISTS seen (id TEXT PRIMARY KEY)")
        self._conn.commit()

    def claim(self, provider_message_id: str) -> bool:
        """True if this is the first time the id is seen; False for duplicates."""
        cur = self._conn.execute(
            "INSERT OR IGNORE INTO seen(id) VALUES (?)", (provider_message_id,)
        )
        self._conn.commit()
        return cur.rowcount == 1

    def close(self) -> None:
        self._conn.close()
