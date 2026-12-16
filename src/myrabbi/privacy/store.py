"""Per-user key/value store (SQLite).

The API has no way to *name* another user except through :meth:`read_as`, which exists
so that cross-user attempts are explicit, auditable and testable: it raises
:class:`CrossUserAccessError` and never returns data. All SQL is parameterised and every
query is constrained by ``user_id`` taken from the caller's :class:`UserContext`.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from myrabbi.audit import AuditEvent, AuditLog
from myrabbi.errors import CrossUserAccessError
from myrabbi.privacy.ids import UserContext


class UserDataStore:
    def __init__(self, db_path: Path | str, audit: AuditLog | None = None) -> None:
        self._conn = sqlite3.connect(str(db_path))
        self._audit = audit
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS user_data ("
            " user_id TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL,"
            " PRIMARY KEY (user_id, key))"
        )
        self._conn.commit()

    def put(self, ctx: UserContext, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO user_data(user_id, key, value) VALUES (?, ?, ?)"
            " ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value",
            (ctx.user_id, key, value),
        )
        self._conn.commit()

    def get(self, ctx: UserContext, key: str) -> str | None:
        row = self._conn.execute(
            "SELECT value FROM user_data WHERE user_id = ? AND key = ?", (ctx.user_id, key)
        ).fetchone()
        return None if row is None else str(row[0])

    def delete(self, ctx: UserContext, key: str) -> bool:
        """Delete one of THIS user's keys (``ctx`` is the only user it can name)."""
        cur = self._conn.execute(
            "DELETE FROM user_data WHERE user_id = ? AND key = ?", (ctx.user_id, key)
        )
        self._conn.commit()
        return cur.rowcount > 0

    def read_as(self, ctx: UserContext, owner_user_id: str, key: str) -> str | None:
        """Read ``owner_user_id``'s data on behalf of ``ctx``. Only allowed for self."""
        if owner_user_id != ctx.user_id:
            if self._audit is not None:
                self._audit.append(
                    AuditEvent(
                        kind="cross_user_access",
                        user_hash=ctx.user_id,
                        rule_ids=("C10",),
                        outcome="denied",
                    )
                )
            raise CrossUserAccessError("cross-user data access denied")
        return self.get(ctx, key)

    def erase_user(self, ctx: UserContext) -> int:
        """Right-to-erasure: delete everything stored for this user."""
        cur = self._conn.execute("DELETE FROM user_data WHERE user_id = ?", (ctx.user_id,))
        self._conn.commit()
        return cur.rowcount

    def close(self) -> None:
        self._conn.close()
