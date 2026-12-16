"""Per-user persistence for the conversation features (bookmarks, study plan, location, convention,
reminder opt-ins).

Privacy rules (each covered by tests):

* Everything is stored through :class:`UserDataStore`, so the existing erase path
  (``erase_user`` on "delete my information" / "withdraw consent") removes it.
* NOTHING stored is message text. Values are small structured records: opaque ids, a closed ``kind``,
  a pointer label produced by the calendar code or the library (e.g. "Arachin 29"), ISO dates, a
  catalogued city id, a convention preset name, reminder category values.
* Writes happen only with the existing ``profile-storage`` consent. Without it the router keeps the
  same facts in the in-memory session only (30 minutes) and says so.
* Reading is fail-closed: a corrupt or hand-edited value is treated as absent, never repaired by
  guessing and never raised to the user.
* Explicit coordinates the user types are NEVER persisted (only catalogued city ids are).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date

from myrabbi.conversation import feature_data as fd
from myrabbi.conversation.consent import PROFILE_STORAGE, ConsentLedger
from myrabbi.privacy.ids import UserContext
from myrabbi.privacy.store import UserDataStore

K_LOC = "feat.loc"
K_CONV = "feat.conv"
K_REMIND = "feat.remind"
K_BOOKMARKS = "feat.bookmarks"
K_PLAN = "feat.plan"

MAX_BOOKMARKS = 50
MAX_DONE_DAYS = 400
BOOKMARK_KINDS = frozenset({"daf", "parasha", "ref"})
PLAN_KINDS = frozenset({"daf", "parasha"})
REMIND_CATEGORIES = frozenset({"daf_yomi", "parasha", "zmanim", "holiday", "fast_day"})
_BM_ID = re.compile(r"^bk-[0-9a-f]{6}$")
_PLAN_ID = re.compile(r"^sp-[0-9a-f]{6}$")
_LABEL = re.compile(r"^[^\x00-\x1f“”  ]{1,200}$")


@dataclass(frozen=True, slots=True)
class Bookmark:
    id: str
    kind: str
    label: str


@dataclass(frozen=True, slots=True)
class Plan:
    id: str
    kind: str
    start: date
    done: tuple[date, ...] = ()


def bookmark_id(user_id: str, kind: str, label: str, attempt: int = 0) -> str:
    h = hashlib.sha256(f"{user_id}|bookmark|{kind}|{label}".encode()).hexdigest()
    return "bk-" + h[attempt * 6 : attempt * 6 + 6]


def plan_id(user_id: str, kind: str, start: date) -> str:
    h = hashlib.sha256(f"{user_id}|plan|{kind}|{start.isoformat()}".encode()).hexdigest()
    return "sp-" + h[:6]


class FeatureStore:
    def __init__(self, data: UserDataStore, consent: ConsentLedger) -> None:
        self._data, self._consent = data, consent

    def can_store(self, ctx: UserContext) -> bool:
        return self._consent.has(ctx, PROFILE_STORAGE)

    # ---- raw JSON, fail closed -------------------------------------------------------------

    def _load(self, ctx: UserContext, key: str) -> object | None:
        raw = self._data.get(ctx, key)
        if raw is None:
            return None
        try:
            v: object = json.loads(raw)
        except ValueError:
            return None
        return v

    def _save(self, ctx: UserContext, key: str, value: object) -> None:
        self._data.put(ctx, key, json.dumps(value, sort_keys=True, separators=(",", ":")))

    def _delete(self, ctx: UserContext, key: str) -> None:
        self._data.delete(ctx, key)

    # ---- location (catalogued city id only) ------------------------------------------------

    def city(self, ctx: UserContext) -> fd.City | None:
        v = self._load(ctx, K_LOC)
        if isinstance(v, dict) and isinstance(v.get("city"), str):
            return fd.city_by_id(v["city"])
        return None

    def set_city(self, ctx: UserContext, city_id: str) -> None:
        if fd.city_by_id(city_id) is None:
            raise ValueError("unknown city id")
        self._save(ctx, K_LOC, {"city": city_id})

    def clear_city(self, ctx: UserContext) -> None:
        self._delete(ctx, K_LOC)

    # ---- convention (preset name only) -----------------------------------------------------

    def convention(self, ctx: UserContext) -> str | None:
        v = self._load(ctx, K_CONV)
        if isinstance(v, dict) and isinstance(v.get("name"), str):
            p = fd.convention_by_name(v["name"])
            return None if p is None else p.name
        return None

    def set_convention(self, ctx: UserContext, name: str) -> None:
        if fd.convention_by_name(name) is None:
            raise ValueError("unknown convention")
        self._save(ctx, K_CONV, {"name": name})

    # ---- reminder opt-ins (category values only) -------------------------------------------

    def reminders(self, ctx: UserContext) -> frozenset[str]:
        v = self._load(ctx, K_REMIND)
        if isinstance(v, dict) and isinstance(v.get("cats"), list):
            return frozenset(c for c in v["cats"] if isinstance(c, str) and c in REMIND_CATEGORIES)
        return frozenset()

    def set_reminders(self, ctx: UserContext, cats: frozenset[str]) -> None:
        clean = sorted(c for c in cats if c in REMIND_CATEGORIES)
        if clean:
            self._save(ctx, K_REMIND, {"cats": clean})
        else:
            self._delete(ctx, K_REMIND)

    # ---- bookmarks -------------------------------------------------------------------------

    def bookmarks(self, ctx: UserContext) -> tuple[Bookmark, ...]:
        v = self._load(ctx, K_BOOKMARKS)
        if not isinstance(v, list):
            return ()
        out: list[Bookmark] = []
        for item in v[:MAX_BOOKMARKS]:
            if not isinstance(item, dict):
                continue
            i, k, label = item.get("id"), item.get("kind"), item.get("label")
            if (
                isinstance(i, str)
                and _BM_ID.match(i)
                and k in BOOKMARK_KINDS
                and isinstance(label, str)
                and _LABEL.match(label)
            ):
                out.append(Bookmark(i, str(k), label))
        return tuple(out)

    def add_bookmark(self, ctx: UserContext, kind: str, label: str) -> tuple[Bookmark, bool] | None:
        """Add (idempotently). ``None`` when the list is full or the input is not storable."""
        if kind not in BOOKMARK_KINDS or not _LABEL.match(label):
            return None
        cur = list(self.bookmarks(ctx))
        for b in cur:
            if b.kind == kind and b.label == label:
                return b, False
        if len(cur) >= MAX_BOOKMARKS:
            return None
        taken = {b.id for b in cur}
        for attempt in range(5):
            bid = bookmark_id(ctx.user_id, kind, label, attempt)
            if bid not in taken:
                break
        else:
            return None
        b = Bookmark(bid, kind, label)
        cur.append(b)
        self._save(ctx, K_BOOKMARKS, [{"id": x.id, "kind": x.kind, "label": x.label} for x in cur])
        return b, True

    def remove_bookmark(self, ctx: UserContext, bid: str) -> bool:
        cur = list(self.bookmarks(ctx))
        keep = [b for b in cur if b.id != bid]
        if len(keep) == len(cur):
            return False
        if keep:
            self._save(
                ctx, K_BOOKMARKS, [{"id": x.id, "kind": x.kind, "label": x.label} for x in keep]
            )
        else:
            self._delete(ctx, K_BOOKMARKS)
        return True

    # ---- study plan ------------------------------------------------------------------------

    def plan(self, ctx: UserContext) -> Plan | None:
        v = self._load(ctx, K_PLAN)
        if not isinstance(v, dict):
            return None
        i, k, start, done = v.get("id"), v.get("kind"), v.get("start"), v.get("done", [])
        if not (isinstance(i, str) and _PLAN_ID.match(i) and k in PLAN_KINDS):
            return None
        try:
            s = date.fromisoformat(str(start))
            days = tuple(sorted({date.fromisoformat(str(x)) for x in done[:MAX_DONE_DAYS]}))
        except (ValueError, TypeError):
            return None
        return Plan(i, str(k), s, days)

    def save_plan(self, ctx: UserContext, plan: Plan) -> None:
        self._save(
            ctx,
            K_PLAN,
            {
                "id": plan.id,
                "kind": plan.kind,
                "start": plan.start.isoformat(),
                "done": [d.isoformat() for d in plan.done[-MAX_DONE_DAYS:]],
            },
        )

    def delete_plan(self, ctx: UserContext) -> bool:
        had = self.plan(ctx) is not None
        self._delete(ctx, K_PLAN)
        return had
