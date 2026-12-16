"""Explicit, pure profile edit operations (Phase 3): add / remove / replace / clear.

Every operation returns a NEW ``Profile`` (version + 1, so the snapshot digest changes and any
verification record bound to the old profile can no longer be used). Nothing is inferred and no
operation silently does nothing: removing or replacing something that was never declared raises
``ProfileEditError`` so the conversation can tell the user. A value is identified by its stable
``slug`` (casefold, whitespace-collapsed), the same identity scope matching uses.

Distinctions enforced here:
* the personal rabbi is a separate field from the general authorities and is never copied into them;
* a custom is either followed or denied, never both (declaring one revokes the other);
* a topic authority is set per topic and replaces the previous one for that topic.
"""

from __future__ import annotations

from myrabbi.profiles.model import Declared, Profile, slug


class ProfileEditError(ValueError):
    """The requested edit does not apply to the stored profile (nothing was changed)."""


def _decl(value: str) -> Declared:
    v = " ".join(value.split())[:120]
    if not v or not slug(v):
        raise ProfileEditError("an empty value cannot be declared")
    return Declared(value=v)


def _without(items: tuple[Declared, ...], value: str) -> tuple[Declared, ...]:
    key = slug(value)
    return tuple(d for d in items if slug(d.value) != key)


def _has(items: tuple[Declared, ...], value: str) -> bool:
    key = slug(value)
    return any(slug(d.value) == key for d in items)


# ---- personal rabbi (separate from general authorities) ---------------------------------------


def personal_rabbi_set(p: Profile, value: str) -> Profile:
    """Set or replace the personal rabbi. The previous one is gone from the profile."""
    return p.with_update(personal_rabbi=_decl(value))


def personal_rabbi_clear(p: Profile) -> Profile:
    if p.personal_rabbi is None:
        raise ProfileEditError("no personal rabbi is recorded")
    return p.with_update(personal_rabbi=None)


# ---- general authorities -----------------------------------------------------------------------


def authority_add(p: Profile, value: str) -> Profile:
    d = _decl(value)
    if _has(p.primary_authorities, d.value):
        return p  # already declared: idempotent, no new version
    return p.with_update(primary_authorities=(*p.primary_authorities, d))


def authority_remove(p: Profile, value: str) -> Profile:
    if not _has(p.primary_authorities, value):
        raise ProfileEditError("that authority is not in the profile")
    return p.with_update(primary_authorities=_without(p.primary_authorities, value))


def authority_replace(p: Profile, old: str, new: str) -> Profile:
    if not _has(p.primary_authorities, old):
        raise ProfileEditError("that authority is not in the profile")
    d = _decl(new)
    out: list[Declared] = []
    for cur in p.primary_authorities:
        if slug(cur.value) == slug(old):
            if not _has(tuple(out), d.value):
                out.append(d)
        elif slug(cur.value) != slug(d.value):
            out.append(cur)
    return p.with_update(primary_authorities=tuple(out))


def authority_clear(p: Profile) -> Profile:
    if not p.primary_authorities:
        raise ProfileEditError("no authorities are recorded")
    return p.with_update(primary_authorities=())


# ---- topic-specific authorities ----------------------------------------------------------------


def topic_authority_set(p: Profile, topic: str, value: str) -> Profile:
    t = slug(topic)
    if not t:
        raise ProfileEditError("a topic is required")
    return p.with_update(topic_authorities={**p.topic_authorities, t: _decl(value)})  # type: ignore[arg-type]


def topic_authority_remove(p: Profile, topic: str) -> Profile:
    t = slug(topic)
    if t not in p.topic_authorities:
        raise ProfileEditError("no authority is recorded for that topic")
    rest = {k: v for k, v in p.topic_authorities.items() if k != t}
    return p.with_update(topic_authorities=rest)  # type: ignore[arg-type]


def topic_authorities_clear(p: Profile) -> Profile:
    if not p.topic_authorities:
        raise ProfileEditError("no topic-specific authorities are recorded")
    return p.with_update(topic_authorities={})  # type: ignore[arg-type]


# ---- customs (followed vs explicitly denied) ----------------------------------------------------


def custom_add(p: Profile, value: str) -> Profile:
    d = _decl(value)
    kept = p.minhagim if _has(p.minhagim, d.value) else (*p.minhagim, d)
    return p.with_update(minhagim=kept, denied_minhagim=_without(p.denied_minhagim, d.value))


def custom_deny(p: Profile, value: str) -> Profile:
    d = _decl(value)
    denied = p.denied_minhagim if _has(p.denied_minhagim, d.value) else (*p.denied_minhagim, d)
    return p.with_update(denied_minhagim=denied, minhagim=_without(p.minhagim, d.value))


def custom_remove(p: Profile, value: str) -> Profile:
    if not _has(p.minhagim, value) and not _has(p.denied_minhagim, value):
        raise ProfileEditError("that custom is not in the profile")
    return p.with_update(
        minhagim=_without(p.minhagim, value), denied_minhagim=_without(p.denied_minhagim, value)
    )


def custom_replace(p: Profile, old: str, new: str) -> Profile:
    if not _has(p.minhagim, old):
        raise ProfileEditError("that custom is not in the profile")
    return custom_add(custom_remove(p, old), new)


def custom_clear(p: Profile) -> Profile:
    if not p.minhagim and not p.denied_minhagim:
        raise ProfileEditError("no customs are recorded")
    return p.with_update(minhagim=(), denied_minhagim=())
