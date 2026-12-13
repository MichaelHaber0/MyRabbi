"""Append-only, hash-chained audit log (JSON Lines).

Privacy rule: audit events carry *reason codes, rule ids and hashed user ids only*.
Never message text, phone numbers, or model prompts. ``detail`` values are
restricted to short scalar strings/ints/bools and are length-capped to make
accidental PII dumping harder (this is a guard rail, not a guarantee).

Tamper evidence: each entry stores ``prev`` (hash of the previous entry) and ``hash``.
``verify()`` recomputes the chain. If the log cannot be written, callers must fail
closed (see :class:`myrabbi.errors.AuditIntegrityError`).
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.errors import AuditIntegrityError

GENESIS = "0" * 64
MAX_DETAIL_LEN = 120


class AuditEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: str = Field(min_length=1, max_length=64)
    user_hash: str | None = Field(default=None, max_length=64)
    rule_ids: tuple[str, ...] = ()
    outcome: str = Field(min_length=1, max_length=32)
    detail: Mapping[str, str | int | bool] = Field(default_factory=dict)


def _digest(prev: str, body: str) -> str:
    return hashlib.sha256(f"{prev}\n{body}".encode()).hexdigest()


class AuditLog:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch(exist_ok=True)
        except OSError as exc:
            raise AuditIntegrityError(f"audit log not writable: {exc}") from exc

    @property
    def path(self) -> Path:
        return self._path

    def _last_hash(self) -> str:
        last = GENESIS
        with self._path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    last = json.loads(line)["hash"]
        return last

    def append(self, event: AuditEvent) -> str:
        detail = {
            k: (v[:MAX_DETAIL_LEN] if isinstance(v, str) else v) for k, v in event.detail.items()
        }
        payload = {
            "ts": datetime.now(UTC).isoformat(),
            "kind": event.kind,
            "user_hash": event.user_hash,
            "rule_ids": list(event.rule_ids),
            "outcome": event.outcome,
            "detail": detail,
        }
        body = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        with self._lock:
            try:
                prev = self._last_hash()
                entry_hash = _digest(prev, body)
                record = json.dumps(
                    {"prev": prev, "hash": entry_hash, "body": payload},
                    sort_keys=True,
                    ensure_ascii=False,
                )
                with self._path.open("a", encoding="utf-8") as fh:
                    fh.write(record + "\n")
                    fh.flush()
            except (OSError, ValueError, KeyError) as exc:
                raise AuditIntegrityError(f"audit append failed: {exc}") from exc
        return entry_hash

    def verify(self) -> int:
        """Return the number of valid entries; raise if the chain is broken."""
        prev = GENESIS
        count = 0
        try:
            with self._path.open(encoding="utf-8") as fh:
                for lineno, line in enumerate(fh, start=1):
                    if not line.strip():
                        continue
                    rec = json.loads(line)
                    body = json.dumps(rec["body"], sort_keys=True, ensure_ascii=False)
                    if rec["prev"] != prev or rec["hash"] != _digest(prev, body):
                        raise AuditIntegrityError(f"audit chain broken at line {lineno}")
                    prev = rec["hash"]
                    count += 1
        except (OSError, ValueError, KeyError) as exc:
            raise AuditIntegrityError(f"audit log unreadable/corrupt: {exc}") from exc
        return count

    def events(self) -> list[dict[str, object]]:
        self.verify()
        with self._path.open(encoding="utf-8") as fh:
            return [json.loads(line)["body"] for line in fh if line.strip()]
