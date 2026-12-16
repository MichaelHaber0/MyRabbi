"""Phase 3 architect defect: profile updates (regression tests written BEFORE the fix).

Original failure (Phase 2 ``conversation/handler.py::_build_profile``): setting the personal rabbi
APPENDED the new rabbi to ``primary_authorities`` and never removed the old one, and the personal
rabbi was conflated with general authorities. After "change preferences -> rabbi: Rabbi New" the
profile still listed ``Rabbi Old`` among the authorities that scope matching trusts, so a replaced
preference kept influencing which reviewed answers applied. There was no way to remove or clear an
authority or custom at all.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from myrabbi.authority.scope import ScopeStatus, match_scope
from myrabbi.conversation.demo import DemoWorld, build_world
from myrabbi.profiles import edit
from myrabbi.profiles.model import Declared, Profile, slug
from tests.conftest import PINS
from tests.reviewed_helpers import scope

A = "+15550000001"
PV = PINS.authority_policy_version


@pytest.fixture
def w(tmp_path: Path) -> Iterator[DemoWorld]:
    world = build_world(tmp_path)
    yield world
    world.close()


def ctx(w: DemoWorld, who: str = A):  # type: ignore[no-untyped-def]
    return w.processor._hasher.context_for(who)


def onboard(w: DemoWorld, rabbi: str = "Rabbi Old") -> None:
    for t in ("hi", "yes", "Sephardic", "Synthetic Community A", rabbi, "skip", "english", "short"):
        w.say(A, t)
    w.say(A, "yes")


def profile(w: DemoWorld) -> Profile:
    p = w.profiles.load(ctx(w))
    assert p is not None
    return p


# ---- the original failure, end to end ------------------------------------------------------------


def test_changing_the_personal_rabbi_does_not_keep_the_old_rabbi_anywhere(w: DemoWorld) -> None:
    onboard(w, "Rabbi Old")
    assert profile(w).personal_rabbi is not None
    for t in ("change preferences", "rabbi", "Rabbi New", "yes"):
        w.say(A, t)
    p = profile(w)
    assert p.personal_rabbi is not None and p.personal_rabbi.value == "Rabbi New"
    everything = p.model_dump_json().casefold()
    assert "rabbi old" not in everything
    assert "rabbi old" not in " ".join(p.snapshot().authorities)


def test_a_personal_rabbi_is_not_a_general_authority(w: DemoWorld) -> None:
    onboard(w, "Rabbi Old")
    p = profile(w)
    assert not p.primary_authorities
    assert slug("Rabbi Old") not in p.snapshot().authorities


def test_the_personal_rabbi_can_never_satisfy_an_authority_scope() -> None:
    p = Profile(personal_rabbi=Declared(value="synthetic-posek-a"))
    sp = scope(primary_authorities=frozenset({"synthetic-posek-a"}))
    verdict = match_scope(sp, p.snapshot(), policy_version=PV)
    assert verdict.status is not ScopeStatus.MATCH


# ---- explicit operations -------------------------------------------------------------------------


def test_authority_add_remove_replace_clear() -> None:
    p = Profile()
    p = edit.authority_add(p, "Rav A")
    p = edit.authority_add(p, "rav   a")  # same declaration, idempotent
    p = edit.authority_add(p, "Rav B")
    assert [d.value for d in p.primary_authorities] == ["Rav A", "Rav B"]
    p = edit.authority_replace(p, "Rav A", "Rav C")
    assert [d.value for d in p.primary_authorities] == ["Rav C", "Rav B"]
    p = edit.authority_remove(p, "Rav B")
    assert [d.value for d in p.primary_authorities] == ["Rav C"]
    p = edit.authority_clear(p)
    assert p.primary_authorities == ()
    assert p.version == 6  # every operation produced a new version


def test_removing_or_replacing_something_not_declared_is_an_error_not_a_silent_noop() -> None:
    p = edit.authority_add(Profile(), "Rav A")
    with pytest.raises(edit.ProfileEditError):
        edit.authority_remove(p, "Rav Z")
    with pytest.raises(edit.ProfileEditError):
        edit.authority_replace(p, "Rav Z", "Rav Y")
    with pytest.raises(edit.ProfileEditError):
        edit.custom_remove(Profile(), "never-declared")


def test_personal_rabbi_set_replaces_and_clear_removes_without_touching_authorities() -> None:
    p = edit.authority_add(Profile(), "Rav A")
    p = edit.personal_rabbi_set(p, "Rabbi Old")
    p = edit.personal_rabbi_set(p, "Rabbi New")
    assert p.personal_rabbi is not None and p.personal_rabbi.value == "Rabbi New"
    assert [d.value for d in p.primary_authorities] == ["Rav A"]
    p = edit.personal_rabbi_clear(p)
    assert p.personal_rabbi is None and [d.value for d in p.primary_authorities] == ["Rav A"]


def test_topic_authority_set_replaces_remove_and_clear() -> None:
    p = edit.topic_authority_set(Profile(), "Shabbat", "Rav A")
    p = edit.topic_authority_set(p, "shabbat", "Rav B")  # replaces for that topic
    assert (
        list(p.topic_authorities) == ["shabbat"] and p.topic_authorities["shabbat"].value == "Rav B"
    )
    p = edit.topic_authority_remove(p, "Shabbat")
    assert p.topic_authorities == {}
    p = edit.topic_authority_set(p, "x", "Rav A")
    assert edit.topic_authorities_clear(p).topic_authorities == {}


def test_custom_follow_and_deny_are_mutually_exclusive() -> None:
    p = edit.custom_add(Profile(), "custom-x")
    assert slug("custom-x") in p.snapshot().customs
    p = edit.custom_deny(p, "custom-x")  # a changed mind revokes the earlier declaration
    snap = p.snapshot()
    assert slug("custom-x") not in snap.customs and slug("custom-x") in snap.denied_customs
    p = edit.custom_add(p, "custom-x")
    snap = p.snapshot()
    assert slug("custom-x") in snap.customs and slug("custom-x") not in snap.denied_customs
    p = edit.custom_clear(p)
    assert not p.snapshot().customs


def test_a_revoked_authority_stops_influencing_scope_matching_immediately() -> None:
    sp = scope(primary_authorities=frozenset({"rav-a"}))
    p = edit.authority_add(Profile(), "Rav A")
    assert match_scope(sp, p.snapshot(), policy_version=PV).status is ScopeStatus.MATCH
    removed = edit.authority_remove(p, "Rav A")
    assert match_scope(sp, removed.snapshot(), policy_version=PV).status is not ScopeStatus.MATCH
    assert (
        p.snapshot().digest != removed.snapshot().digest
    )  # old verification records can't be reused


def test_a_replaced_authority_cannot_match_the_old_authority_scope() -> None:
    sp = scope(primary_authorities=frozenset({"rav-a"}))
    p = edit.authority_replace(edit.authority_add(Profile(), "Rav A"), "Rav A", "Rav B")
    assert match_scope(sp, p.snapshot(), policy_version=PV).status is ScopeStatus.NO_MATCH


# ---- through the conversation --------------------------------------------------------------------


def say(w: DemoWorld, text: str) -> str:
    return "\n".join(w.say(A, text))


def test_conversation_commands_edit_the_stored_profile(w: DemoWorld) -> None:
    onboard(w)
    assert "Rabbi Old" not in "".join(a.value for a in profile(w).primary_authorities)
    r = say(w, "add authority Rav Alpha")
    assert "Rav Alpha" in r
    say(w, "add authority Rav Beta")
    assert [d.value for d in profile(w).primary_authorities] == ["Rav Alpha", "Rav Beta"]
    say(w, "replace authority Rav Alpha with Rav Gamma")
    assert [d.value for d in profile(w).primary_authorities] == ["Rav Gamma", "Rav Beta"]
    say(w, "remove authority Rav Beta")
    assert [d.value for d in profile(w).primary_authorities] == ["Rav Gamma"]
    say(w, "clear my authorities")
    assert profile(w).primary_authorities == ()


def test_conversation_my_rabbi_commands_replace_and_clear(w: DemoWorld) -> None:
    onboard(w)
    say(w, "my rabbi is Rabbi Newer")
    assert profile(w).personal_rabbi is not None
    assert profile(w).personal_rabbi.value == "Rabbi Newer"  # type: ignore[union-attr]
    say(w, "remove my rabbi")
    assert profile(w).personal_rabbi is None
    assert "rabbi old" not in profile(w).model_dump_json().casefold()


def test_conversation_custom_commands(w: DemoWorld) -> None:
    onboard(w)
    say(w, "add custom Custom X")
    assert slug("Custom X") in profile(w).snapshot().customs
    say(w, "i do not follow custom x")
    snap = profile(w).snapshot()
    assert slug("Custom X") not in snap.customs and slug("custom x") in snap.denied_customs
    say(w, "clear my customs")
    snap = profile(w).snapshot()
    assert not snap.customs and not snap.denied_customs


def test_conversation_remove_something_not_declared_says_so_and_changes_nothing(
    w: DemoWorld,
) -> None:
    onboard(w)
    before = profile(w)
    r = say(w, "remove authority Nobody")
    assert "not" in r.casefold() and profile(w) == before


def test_profile_commands_without_a_saved_profile_never_create_one(w: DemoWorld) -> None:
    r = say(w, "add authority Rav Alpha")
    assert w.profiles.load(ctx(w)) is None
    assert "change preferences" in r.casefold()


def test_editing_a_profile_requires_the_consent_that_saving_it_required(w: DemoWorld) -> None:
    onboard(w)
    say(w, "withdraw consent")
    r = say(w, "add authority Rav Alpha")
    assert w.profiles.load(ctx(w)) is None and "change preferences" in r.casefold()


def test_a_profile_edit_bumps_the_version_and_digest(w: DemoWorld) -> None:
    onboard(w)
    v0 = profile(w)
    say(w, "add authority Rav Alpha")
    v1 = profile(w)
    assert v1.version == v0.version + 1 and v1.digest() != v0.digest()
