"""Consent records. One per (user, purpose); withdrawal is recorded, erasure removes everything."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from myrabbi.privacy.ids import UserContext

PROFILE_STORAGE = "profile-storage"
NOTICE_VERSION = "consent-notice-v1-DRAFT"  # wording needs legal/privacy review (B-022)


@dataclass(frozen=True, slots=True)
class ConsentRecord:
    purpose: str
    notice_version: str
    granted_at: float
    withdrawn_at: float | None = None


class ConsentLedger:
    def __init__(self, path: Path | None = None) -> None:
        self._by_user: dict[str, dict[str, ConsentRecord]] = {}
        self._path = path
        if path is not None and path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    if rec.get("erased"):
                        self._by_user.pop(rec["user"], None)
                    else:
                        self._by_user.setdefault(rec["user"], {})[rec["purpose"]] = ConsentRecord(
                            rec["purpose"],
                            rec["notice_version"],
                            rec["granted_at"],
                            rec["withdrawn_at"],
                        )

    def _persist(self, rec: dict[str, object]) -> None:
        if self._path is not None:
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, sort_keys=True) + "\n")

    def grant(self, ctx: UserContext, purpose: str, *, now: float | None = None) -> ConsentRecord:
        r = ConsentRecord(purpose, NOTICE_VERSION, now if now is not None else time.time())
        self._by_user.setdefault(ctx.user_id, {})[purpose] = r
        self._persist({"user": ctx.user_id, **asdict(r)})
        return r

    def withdraw(self, ctx: UserContext, purpose: str, *, now: float | None = None) -> bool:
        cur = self._by_user.get(ctx.user_id, {}).get(purpose)
        if cur is None or cur.withdrawn_at is not None:
            return False
        r = ConsentRecord(
            cur.purpose, cur.notice_version, cur.granted_at, now if now is not None else time.time()
        )
        self._by_user[ctx.user_id][purpose] = r
        self._persist({"user": ctx.user_id, **asdict(r)})
        return True

    def has(self, ctx: UserContext, purpose: str) -> bool:
        r = self._by_user.get(ctx.user_id, {}).get(purpose)
        return r is not None and r.withdrawn_at is None

    def records(self, ctx: UserContext) -> list[ConsentRecord]:
        return sorted(self._by_user.get(ctx.user_id, {}).values(), key=lambda r: r.purpose)

    def erase(self, ctx: UserContext) -> None:
        self._by_user.pop(ctx.user_id, None)
        self._persist({"user": ctx.user_id, "erased": True})
