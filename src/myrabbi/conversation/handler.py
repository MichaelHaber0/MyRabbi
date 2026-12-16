"""ConversationHandler: onboarding, clarification and commands in front of the verified pipeline."""

from __future__ import annotations

import hashlib
import re

from myrabbi.authority.scope import NO_PROFILE, ProfileSnapshot
from myrabbi.citations import Citation
from myrabbi.classification.classes import QuestionClass
from myrabbi.conversation import clarify, onboarding
from myrabbi.conversation.consent import PROFILE_STORAGE, ConsentLedger
from myrabbi.conversation.features import FeatureRouter, Resubmit
from myrabbi.conversation.replies import DialogReply, Reroute
from myrabbi.conversation.state import Session, SessionStore
from myrabbi.graph import TorahGraph
from myrabbi.pipeline.processor import Classifier
from myrabbi.privacy.ids import UserContext
from myrabbi.privacy.store import UserDataStore
from myrabbi.profiles import edit
from myrabbi.profiles.model import Declared, DeclStatus, Profile
from myrabbi.profiles.store import ProfileStore
from myrabbi.retrieval.engine import Retriever

_PRACTICAL = frozenset(
    {
        QuestionClass.ROUTINE_PRACTICAL,
        QuestionClass.COMPLEX_PRACTICAL,
        QuestionClass.MINHAG,
        QuestionClass.PERSONAL_RELIGIOUS_RULING,
    }
)
_GREETINGS = ("hi", "hello", "hey", "start", "shalom", "שלום", "menu", "help", "/start")


def _n(t: str) -> str:
    return " ".join(t.casefold().replace("’", "'").strip(" .!?").split())


class ConversationHandler:
    def __init__(
        self,
        *,
        profiles: ProfileStore,
        data: UserDataStore,
        consent: ConsentLedger,
        sessions: SessionStore,
        retriever: Retriever,
        classifier: Classifier,
        graph: TorahGraph | None = None,
        needs: tuple[clarify.FactNeed, ...] = clarify.DRAFT_NEEDS,
        features: FeatureRouter | None = None,
    ) -> None:
        self._features = features
        self._profiles, self._data, self._consent = profiles, data, consent
        self._sessions, self._r, self._classifier = sessions, retriever, classifier
        self._graph, self._needs = graph, needs

    # ---- entry ----------------------------------------------------------------------------

    def handle(self, ctx: UserContext, text: str) -> DialogReply | Reroute | None:
        s = self._sessions.get(ctx)
        n = _n(text)
        if n in ("stop", "cancel", "never mind", "nevermind"):
            had = s.step or s.awaiting
            if self._features is not None:
                self._features.cancel(s)
            s.step = s.awaiting = None
            s.pending.clear()
            return DialogReply("admin.cancelled" if had else "admin.help")
        if s.awaiting == "delete":
            return self._confirm_delete(ctx, s, text)
        if self._features is not None and (s.awaiting or "").startswith("feat:"):
            fr = self._features.answer(ctx, s, text, self._needs)
            if isinstance(fr, Resubmit):
                return self._resubmit(ctx, s, fr.text)
            if fr is not None:
                return fr
        g = self._global_command(ctx, s, n)
        if g is not None:
            return g
        if not (s.step or s.awaiting):
            pc = self._profile_command(ctx, s, text)
            if pc is not None:
                return pc
        if s.step or s.awaiting in ("confirm", "which-field", "custom"):
            return self._onboard(ctx, s, text)
        if s.awaiting and s.awaiting.startswith("clarify:"):
            return self._clarify_answer(s, text)
        if s.awaiting == "intent":
            return self._intent_answer(s, text)
        if s.awaiting == "quiz":
            return self._grade_quiz(s, text)
        c = self._question_command(ctx, s, n)
        if c is not None:
            return c
        if self._features is not None:
            ft = self._features.try_handle(ctx, s, text, self._needs)
            if isinstance(ft, Resubmit):
                return self._resubmit(ctx, s, ft.text)
            if ft is not None:
                return ft
        if n in _GREETINGS and self._profiles.load(ctx) is None:
            return self._start_onboarding(ctx, s)
        if n in _GREETINGS:
            return DialogReply("admin.help")
        return self._question(ctx, s, text)

    def _resubmit(self, ctx: UserContext, s: Session, text: str) -> DialogReply | Reroute | None:
        """The user chose one of several questions: handle it as a single message."""
        if self._features is not None:
            ft = self._features.try_handle(ctx, s, text, self._needs, multi=False)
            if isinstance(ft, DialogReply):
                return ft
        return self._question(ctx, s, text)

    # ---- global commands --------------------------------------------------------------------

    def _global_command(self, ctx: UserContext, s: Session, n: str) -> DialogReply | None:
        if n in ("help", "menu", "commands"):
            return DialogReply("admin.help")
        if n in ("delete my information", "delete my data", "delete my information please"):
            s.awaiting = "delete"
            return DialogReply("admin.delete_confirm")
        if n in ("withdraw consent", "i withdraw consent"):
            self._consent.withdraw(ctx, PROFILE_STORAGE)
            self._data.erase_user(ctx)
            self._sessions.drop(ctx)
            return DialogReply("admin.consent_withdrawn")
        if n in ("export my data", "export my information", "download my data"):
            return DialogReply("admin.export", {"data": self._profiles.export(ctx)})
        if n in ("show my profile", "my profile"):
            p = self._profiles.load(ctx)
            if p is None:
                return DialogReply("profile.none")
            return DialogReply(
                "profile.show", {"lines": onboarding.profile_lines(p, confirm=False)}
            )
        if n in (
            "change preferences",
            "change my preferences",
            "update preferences",
            "set up profile",
        ):
            return self._start_onboarding(ctx, s, change=True)
        return None

    # ---- explicit profile edits (add / remove / replace / clear) ----------------------------------

    _CMD = (
        (
            re.compile(r"^(?:my rabbi is|set my rabbi to|change my rabbi to)\s+(?P<a>.+)$", re.I),
            "rabbi-set",
        ),
        (re.compile(r"^(?:remove|clear|delete) my rabbi$", re.I), "rabbi-clear"),
        (re.compile(r"^(?:add authority|i also follow)\s+(?P<a>.+)$", re.I), "auth-add"),
        (re.compile(r"^remove authority\s+(?P<a>.+)$", re.I), "auth-remove"),
        (re.compile(r"^replace authority\s+(?P<a>.+?)\s+with\s+(?P<b>.+)$", re.I), "auth-replace"),
        (re.compile(r"^clear (?:my )?authorit(?:y|ies)$", re.I), "auth-clear"),
        (
            re.compile(r"^for\s+(?P<a>[a-z][a-z \-]{1,30}?),?\s+i follow\s+(?P<b>.+)$", re.I),
            "topic-set",
        ),
        (re.compile(r"^remove (?:my )?authority for\s+(?P<a>.+)$", re.I), "topic-remove"),
        (re.compile(r"^clear (?:my )?topic authorities$", re.I), "topic-clear"),
        (re.compile(r"^add custom\s+(?P<a>.+)$", re.I), "custom-add"),
        (
            re.compile(r"^(?:i do not|i don't|we do not|we don't) follow\s+(?P<a>.+)$", re.I),
            "custom-deny",
        ),
        (re.compile(r"^remove custom\s+(?P<a>.+)$", re.I), "custom-remove"),
        (re.compile(r"^replace custom\s+(?P<a>.+?)\s+with\s+(?P<b>.+)$", re.I), "custom-replace"),
        (re.compile(r"^clear (?:my )?customs$", re.I), "custom-clear"),
    )

    def _profile_command(self, ctx: UserContext, s: Session, text: str) -> DialogReply | None:
        stripped = " ".join(text.split()).strip(" .!")
        for pat, op in self._CMD:
            m = pat.match(stripped)
            if m is None:
                continue
            p = self._profiles.load(ctx) if self._consent.has(ctx, PROFILE_STORAGE) else None
            if p is None:
                return DialogReply("profile.edit_no_profile")
            a, b = m.groupdict().get("a"), m.groupdict().get("b")
            try:
                new = self._apply_edit(p, op, a, b)
            except edit.ProfileEditError as exc:
                return DialogReply("profile.edit_refused", {"reason": str(exc)})
            self._profiles.save(ctx, new)
            s.pending.clear()
            return DialogReply(
                "profile.edit_done", {"lines": onboarding.profile_lines(new, confirm=False)}
            )
        return None

    @staticmethod
    def _apply_edit(p: Profile, op: str, a: str | None, b: str | None) -> Profile:
        x, y = a or "", b or ""
        table = {
            "rabbi-set": lambda: edit.personal_rabbi_set(p, x),
            "rabbi-clear": lambda: edit.personal_rabbi_clear(p),
            "auth-add": lambda: edit.authority_add(p, x),
            "auth-remove": lambda: edit.authority_remove(p, x),
            "auth-replace": lambda: edit.authority_replace(p, x, y),
            "auth-clear": lambda: edit.authority_clear(p),
            "topic-set": lambda: edit.topic_authority_set(p, x, y),
            "topic-remove": lambda: edit.topic_authority_remove(p, x),
            "topic-clear": lambda: edit.topic_authorities_clear(p),
            "custom-add": lambda: edit.custom_add(p, x),
            "custom-deny": lambda: edit.custom_deny(p, x),
            "custom-remove": lambda: edit.custom_remove(p, x),
            "custom-replace": lambda: edit.custom_replace(p, x, y),
            "custom-clear": lambda: edit.custom_clear(p),
        }
        return table[op]()

    def _confirm_delete(self, ctx: UserContext, s: Session, text: str) -> DialogReply:
        if onboarding.is_yes(text):
            self._data.erase_user(ctx)
            self._consent.erase(ctx)
            self._sessions.drop(ctx)
            return DialogReply("admin.deleted")
        s.awaiting = None
        return DialogReply("admin.kept")

    # ---- onboarding -------------------------------------------------------------------------

    def _start_onboarding(
        self, ctx: UserContext, s: Session, *, change: bool = False
    ) -> DialogReply:
        existing = self._profiles.load(ctx)
        s.pending.clear()
        if change and existing is not None and self._consent.has(ctx, PROFILE_STORAGE):
            s.pending["profile"] = existing
            s.awaiting = "which-field"
            return DialogReply(
                "profile.which_part",
                {"lines": onboarding.profile_lines(existing, confirm=False)},
            )
        s.step = "consent"
        return DialogReply("onboarding.consent")

    def _onboard(self, ctx: UserContext, s: Session, text: str) -> DialogReply:
        if s.awaiting == "confirm":
            return self._confirm_profile(ctx, s, text)
        if s.awaiting == "which-field":
            return self._pick_field(s, text)
        if s.awaiting == "custom":
            return self._custom_answer(ctx, s, text)
        step = s.step
        if step == "consent":
            if onboarding.is_yes(text):
                s.step = "tradition"
                return DialogReply("onboarding.step.tradition")
            s.step = None
            return DialogReply("onboarding.declined")
        if step not in onboarding.STEPS:
            s.step = None
            return DialogReply("admin.help")
        return self._take_answer(ctx, s, step, text)

    def _take_answer(self, ctx: UserContext, s: Session, step: str, text: str) -> DialogReply:
        parsed, extra = self._parse(step, text, s)
        if parsed.needs_confirm_custom:
            s.awaiting = "custom"
            s.pending["custom"] = (step, parsed.needs_confirm_custom)
            return DialogReply(
                "onboarding.custom_confirm", {"wording": parsed.needs_confirm_custom}
            )
        if step == "style" and not parsed.values and not parsed.skipped:
            return DialogReply("onboarding.style_retry")
        self._store(s, step, parsed.values, extra)
        return self._advance(ctx, s)

    @staticmethod
    def _parse(step: str, text: str, s: Session) -> tuple[onboarding.Parsed, dict[str, Declared]]:
        extra: dict[str, Declared] = {}
        if step == "tradition":
            return onboarding.parse_traditions(text), extra
        if step == "language":
            return onboarding.parse_language(text), extra
        if step == "style":
            return onboarding.parse_style(text), extra
        if step == "rabbi":
            tp = onboarding.topic_preference(text)
            if tp:
                extra[f"topic:{tp[0]}"] = tp[1]
                return onboarding.Parsed(skipped=True), extra
        if step == "customs":
            items = [x for x in re.split(r"[;\n]", text) if x.strip()]
            vals: list[Declared] = []
            for it in items:
                vals.extend(onboarding.parse_free(it).values)
            return onboarding.Parsed(tuple(vals), skipped=not vals), extra
        return onboarding.parse_free(text), extra

    @staticmethod
    def _store(
        s: Session, step: str, values: tuple[Declared, ...], extra: dict[str, Declared]
    ) -> None:
        if step in ("tradition", "customs"):
            s.pending[step] = values
        elif values:
            s.pending[step] = values[0]
        for k, v in extra.items():
            topics = dict(s.pending.get("topics", {}))  # type: ignore[call-overload]
            topics[k.removeprefix("topic:")] = v
            s.pending["topics"] = topics

    def _advance(self, ctx: UserContext, s: Session) -> DialogReply:
        if s.pending.pop("single", False):
            return self._show_confirmation(ctx, s)
        i = onboarding.STEPS.index(s.step or "tradition")
        if i + 1 < len(onboarding.STEPS):
            s.step = onboarding.STEPS[i + 1]
            return DialogReply(f"onboarding.step.{s.step}")
        return self._show_confirmation(ctx, s)

    def _build_profile(self, ctx: UserContext, s: Session) -> Profile:
        base: Profile = s.pending.get("profile") or Profile()  # type: ignore[assignment]
        pend = s.pending
        trads: tuple[Declared, ...] = pend.get("tradition", ())  # type: ignore[assignment]
        upd: dict[str, object] = {}
        if "tradition" in pend:
            upd["tradition"] = trads[0] if trads else None
            upd["other_traditions"] = trads[1:]
        if "community" in pend:
            upd["community"] = pend["community"]
        if "rabbi" in pend:
            # REPLACES the personal rabbi. It is never copied into the general authorities
            # (Phase 3): the old rabbi cannot linger anywhere and the new one cannot authorise.
            upd["personal_rabbi"] = pend["rabbi"]
        if "customs" in pend:
            upd["minhagim"] = pend["customs"]
        if "language" in pend:
            upd["preferred_language"] = pend["language"]
        if "style" in pend:
            upd["answer_style"] = pend["style"]
        if "topics" in pend:
            upd["topic_authorities"] = {**base.topic_authorities, **pend["topics"]}  # type: ignore[dict-item]
        existing = self._profiles.load(ctx)
        version = (existing.version if existing else 0) + 1
        return base.model_copy(update={**upd, "version": version})

    def _show_confirmation(self, ctx: UserContext, s: Session) -> DialogReply:
        s.step = None
        s.awaiting = "confirm"
        s.pending["built"] = self._build_profile(ctx, s)
        return DialogReply(
            "profile.confirm",
            {"lines": onboarding.profile_lines(s.pending["built"])},  # type: ignore[arg-type]
        )

    def _confirm_profile(self, ctx: UserContext, s: Session, text: str) -> DialogReply:
        if onboarding.is_yes(text):
            p: Profile = s.pending["built"]  # type: ignore[assignment]
            self._consent.grant(ctx, PROFILE_STORAGE)
            self._profiles.save(ctx, p)
            s.awaiting = None
            s.pending.clear()
            return DialogReply("profile.saved")
        s.awaiting = "which-field"
        return DialogReply("profile.which_field")

    def _pick_field(self, s: Session, text: str) -> DialogReply:
        f = next((v for k, v in onboarding.FIELD_ALIASES.items() if k in _n(text)), None)
        if f is None:
            return DialogReply("profile.pick_retry")
        s.awaiting = None
        s.step = f if f in onboarding.STEPS else "tradition"
        s.pending["single"] = True
        return DialogReply(f"onboarding.step.{s.step}")

    def _custom_answer(self, ctx: UserContext, s: Session, text: str) -> DialogReply:
        pend = s.pending.pop("custom")
        step, wording = str(pend[0]), str(pend[1])  # type: ignore[index]
        s.awaiting = None
        if onboarding.is_yes(text):
            d = Declared(value=wording[:120])
            self._store(s, step, (d,), {})
            s.step = step
            return self._advance(ctx, s)
        return DialogReply(f"onboarding.step.{step}")

    # ---- questions + clarification ------------------------------------------------------------

    def _question(self, ctx: UserContext, s: Session, text: str) -> DialogReply | Reroute | None:
        qclass, _refs = self._classifier.classify(text)
        if self._features is not None:
            self._features.forget_topic(s)
        s.last_question, s.last_class = text, qclass
        s.circumstances.clear()
        s.asked.clear()
        s.uncertain.clear()
        s.last_topic = clarify.detect_topic(text)
        s.intent = clarify.detect_intent(text).value
        if qclass not in _PRACTICAL:
            return None
        if s.intent == "unknown" and s.last_topic is None:
            s.awaiting = "intent"
            s.pending["q"] = text
            return DialogReply("clarify.intent")
        return self._plan_next(s, text)

    def _plan_next(self, s: Session, text: str) -> DialogReply | Reroute:
        plan = clarify.plan(s.last_topic, s.circumstances, s.asked, s.uncertain, needs=self._needs)
        if plan.status is clarify.PlanStatus.ASK and plan.need is not None:
            s.awaiting = f"clarify:{plan.need.key}"
            s.pending["q"] = text
            s.asked.append(plan.need.key)
            return DialogReply("clarify.ask", {"prompt": plan.need.prompt})
        if plan.status is clarify.PlanStatus.HAND_TO_RABBI:
            s.awaiting = None
            return DialogReply("clarify.hand_to_rabbi")
        s.awaiting = None
        return Reroute(text)

    def _clarify_answer(self, s: Session, text: str) -> DialogReply | Reroute:
        key = (s.awaiting or "").removeprefix("clarify:")
        q = str(s.pending.get("q", s.last_question or ""))
        if onboarding.is_yes(text):
            s.circumstances[key] = "yes"
        elif onboarding.is_no(text):
            s.circumstances[key] = "no"
        else:
            s.uncertain.append(key)
        s.awaiting = None
        return self._plan_next(s, q)

    def _intent_answer(self, s: Session, text: str) -> Reroute:
        n = _n(text)
        s.intent = "practical" if "real" in n or "now" in n else "hypothetical"
        s.awaiting = None
        return Reroute(str(s.pending.get("q", s.last_question or "")))

    # ---- question commands ---------------------------------------------------------------------

    def _question_command(
        self, ctx: UserContext, s: Session, n: str
    ) -> DialogReply | Reroute | None:
        if n in ("show source", "show the source", "source", "show context"):
            if not s.last_refs:
                return DialogReply("admin.no_last")
            s.keep_refs = True
            return Reroute(s.last_refs[0][0])
        if n in ("original hebrew", "show original hebrew", "show the original hebrew", "hebrew"):
            if not s.last_refs:
                return DialogReply("admin.no_last")
            s.prefer_hebrew = True
            s.keep_refs = True
            return Reroute(s.last_refs[0][0])
        if n in ("explain source", "explain the source", "explain", "explain this"):
            return DialogReply("admin.explain_source")
        if n in ("commentaries", "show commentaries", "commentary"):
            return self._commentaries(s)
        if n in ("what does my tradition say", "what does my tradition say?", "my tradition"):
            if s.last_question is None:
                return DialogReply("admin.no_last")
            if self._profiles.load(ctx) is None:
                return DialogReply("profile.none")
            return Reroute(s.last_question)
        if n in ("show different opinions", "different opinions", "show opinions"):
            return self._opinions(s)
        if n.startswith("quiz"):
            return self._quiz(s)
        if n.startswith("prepare this question for my rabbi") or n == "prepare for my rabbi":
            return self._rabbi_brief(ctx, s)
        return None

    def _commentaries(self, s: Session) -> DialogReply:
        if not s.last_refs:
            return DialogReply("admin.no_last")
        out: list[str] = []
        for ref, _vt in s.last_refs[:4]:
            others = [o for o, k in self._r.related(ref) if k == "commentary"]
            if others:
                out.append(f"{ref}: " + ", ".join(others[:6]))
        if not out:
            return DialogReply("catalog.no_commentary")
        return DialogReply("catalog.commentary", {"lines": tuple(out)})

    def _opinions(self, s: Session) -> DialogReply:
        if not s.last_refs:
            return DialogReply("admin.no_last")
        lines: list[str] = []
        if self._graph is not None:
            for ref, _vt in s.last_refs[:4]:
                for kind, items in self._graph.perspectives("ref:" + ref).items():
                    for other, state in items[:5]:
                        lines.append(
                            f"- {ref} {kind.replace('_', ' ')} {other.removeprefix('ref:')} [{state}]"
                        )
        if not lines:
            return DialogReply("catalog.no_opinions")
        return DialogReply("catalog.relationships", {"lines": tuple(lines)})

    def _quiz(self, s: Session) -> DialogReply:
        opts: list[str] = []
        frag: tuple[str, str, str] | None = None
        for ref, vt in s.last_refs:
            hits = [h for h in self._r.lookup_ref(ref) if h.version_title == vt]
            if hits and frag is None and len(hits[0].text.split()) >= 4:
                words = hits[0].text.split()
                frag = (ref, vt, " ".join(words[: min(8, len(words))]))
            if ref not in opts:
                opts.append(ref)
        if frag is None or len(opts) < 2:
            return DialogReply("admin.quiz_need_two")
        opts = opts[:3]
        order = sorted(opts, key=lambda o: hashlib.sha256((frag[2] + o).encode()).hexdigest())
        letter = "ABC"[order.index(frag[0])]
        s.awaiting, s.quiz_answer = "quiz", letter
        body = tuple(f"{'ABC'[i]}) {o}" for i, o in enumerate(order))
        return DialogReply(
            "quiz.question",
            {"options": body},
            quotes=(Citation(ref=frag[0], version_title=frag[1], quote=frag[2]),),
        )

    def _grade_quiz(self, s: Session, text: str) -> DialogReply:
        ans = _n(text).upper()[:1]
        s.awaiting = None
        right = s.quiz_answer
        s.quiz_answer = None
        if ans == right:
            return DialogReply("admin.quiz_correct")
        return DialogReply("admin.quiz_wrong", {"letter": right or "?"})

    def _rabbi_brief(self, ctx: UserContext, s: Session) -> DialogReply:
        if s.last_question is None:
            return DialogReply("admin.no_last")
        p = self._profiles.load(ctx) if self._consent.has(ctx, PROFILE_STORAGE) else None
        decl: list[str] = []
        if p is not None:
            for label, d in (("tradition", p.tradition), ("community", p.community)):
                if d and d.status is DeclStatus.DECLARED:
                    decl.append(f"{label}: {onboarding._safe(d.value)}")
        facts = [f"{k}: {v}" for k, v in sorted(s.circumstances.items())]
        facts += [f"{k}: user unsure" for k in s.uncertain]
        refs = ", ".join(r for r, _ in s.last_refs[:6]) or "none located"
        lines = [
            "Summary you can send to your rabbi (copy and paste):",
            "",
            "Question (as I asked it): " + onboarding._safe(s.last_question),
            f"Situation: {s.intent or 'not stated'}",
            "Declared background: " + ("; ".join(decl) or "none shared"),
            "Facts confirmed or unsure: " + ("; ".join(facts) or "none collected"),
            f"Sources the research tool located (unverified relevance): {refs}",
            "Note: MyRabbi is a research tool. It gave no ruling.",
        ]
        return DialogReply("admin.rabbi_brief", {"lines": tuple(lines)})


class SessionProfileProvider:
    """ProfileProvider: stored profile (only with consent) + this question's confirmed facts."""

    def __init__(
        self, profiles: ProfileStore, consent: ConsentLedger, sessions: SessionStore
    ) -> None:
        self._profiles, self._consent, self._sessions = profiles, consent, sessions

    def snapshot_for(self, ctx: UserContext) -> ProfileSnapshot:
        snap = NO_PROFILE
        if self._consent.has(ctx, PROFILE_STORAGE):
            p = self._profiles.load(ctx)
            if p is not None:
                snap = p.snapshot()
        s = self._sessions.peek(ctx)
        if s is not None and s.circumstances:
            snap = snap.with_circumstances(dict(s.circumstances))
        return snap
