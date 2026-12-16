"""Application logic of the reviewer app (no HTTP here).

Hard rules enforced in this module (each has tests):

1. A decision is signed ONLY by the signed-in reviewer's own key, unlocked from their encrypted key
   file with a passphrase typed for THAT action. The signer id always comes from the server-side
   session, never from a form field. Sessions of any role other than ``reviewer`` are refused.
2. Writes go through ``ReviewWorkspace``/``ReviewedAnswerLibrary`` (versioning, append-only
   history, revocation, topic authorisation, ``production`` refusal of synthetic keys unchanged).
3. Everything is validated BEFORE the key is unlocked and before anything is written; a refused
   request leaves no trace in the library or decision log (only in the audit log).
4. Nothing is ever approved by default; the text of a model/engineering draft cannot be signed
   unchanged.
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from myrabbi.audit import AuditEvent, AuditLog
from myrabbi.authority.scope import CircumstanceRule, ExceptionRule, ScopeSpec
from myrabbi.errors import FailClosedError
from myrabbi.library.collections import CORE_POLICY
from myrabbi.library.store import LibraryStore
from myrabbi.pipeline.processor import question_fingerprint
from myrabbi.retrieval.engine import Retriever
from myrabbi.review.models import DecisionKind, ReviewDecision
from myrabbi.review.workspace import ReviewWorkspace, ReviewWorkspaceError, load_directory
from myrabbi.reviewed import (
    ReviewedAnswer,
    ReviewedAnswerLibrary,
    ReviewedLibraryError,
    ReviewerDirectory,
    ReviewerKey,
    Revocation,
)
from myrabbi.reviewed.directory import is_model_identity
from myrabbi.reviewer_app.config import AppConfig
from myrabbi.reviewer_app.keyfile import KeyUnlockError, load_key
from myrabbi.reviewer_app.models import (
    ID_RE,
    ReviewPackage,
    load_packages,
    parse_lines,
)
from myrabbi.reviewer_app.security import (
    REVIEWER_ID_RE,
    Clock,
    LoginThrottle,
    Session,
    SessionStore,
)

Form = Mapping[str, str]
MAX_ANSWER_CHARS = 3000
MAX_REASON_CHARS = 400
MIN_REASON_CHARS = 3
LOGIN_CHALLENGE = b"myrabbi-reviewer-app-login-v1\n"


class AppStartupError(FailClosedError):
    """The application cannot start safely (bad directory, inconsistent production flags)."""


class AuthFailed(FailClosedError):
    """Credentials or key unlock refused. Carries no detail (no oracle)."""


class Locked(AuthFailed):
    """Too many failed attempts for this reviewer id."""


class PackageStatus(StrEnum):
    NEW = "NEW"
    RESEARCH_REQUESTED = "RESEARCH_REQUESTED"
    REJECTED = "REJECTED"
    APPROVED = "APPROVED"
    REVOKED = "REVOKED"


@dataclass(frozen=True, slots=True)
class FormError:
    code: str
    field: str = ""
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ActionResult:
    ok: bool
    errors: tuple[FormError, ...] = ()
    flash: str = ""
    redirect: str = ""
    refused: str = ""  # non-empty: the request itself was refused (HTTP 403), e.g. "forbidden"


@dataclass(frozen=True, slots=True)
class AnswerView:
    entry: ReviewedAnswer
    state: Literal["LIVE", "SUPERSEDED", "REVOKED"]
    revocation: Revocation | None
    signature_ok: bool  # signature valid for the enrolled key (a revoked key reads False)
    key_revoked: bool
    package_id: str = ""


@dataclass(frozen=True, slots=True)
class PackageRow:
    pkg: ReviewPackage
    status: PackageStatus
    live: AnswerView | None


@dataclass(slots=True)
class PackageDetail:
    pkg: ReviewPackage
    status: PackageStatus
    answers: list[AnswerView]
    decisions: list[ReviewDecision]
    next_version: int
    disagreement: bool
    can_sign: bool  # signed-in reviewer is enrolled for this topic
    corpus_available: bool
    must_define: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class LoginResult:
    token: str = ""
    session: Session | None = None
    error: Literal["", "invalid", "locked"] = ""


@dataclass(slots=True)
class Filters:
    status: str = ""
    topic: str = ""
    language: str = ""


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


def _norm(s: str) -> str:
    return " ".join(s.casefold().split())


def reviewer_slug(reviewer_id: str) -> str:
    return reviewer_id.replace("/", "__")


class ReviewerService:
    def __init__(self, cfg: AppConfig, *, clock: Clock = time.monotonic) -> None:
        self.cfg = cfg
        self._lock = threading.RLock()
        self._store: LibraryStore | None = None
        try:
            cfg.workspace.mkdir(parents=True, exist_ok=True)
            self.directory: ReviewerDirectory = load_directory(
                cfg.directory_path, production=cfg.production
            )
            self._check_directory()
            self.audit = AuditLog(cfg.audit_path)
            corpus = cfg.corpus_path if cfg.corpus_path and cfg.corpus_path.exists() else None
            self._store = LibraryStore(corpus or ":memory:", policy=CORE_POLICY)
            self.corpus_available = corpus is not None
            self.retriever = Retriever(self._store)
            self.library = ReviewedAnswerLibrary(
                self.directory, production=cfg.production, store_path=cfg.library_path
            )
            self.workspace = ReviewWorkspace(
                directory=self.directory,
                library=self.library,
                retriever=self.retriever,
                decisions_path=cfg.decisions_path,
                corpus_version=cfg.corpus_version,
            )
        except BaseException as exc:
            self.close()
            if isinstance(exc, AppStartupError):
                raise
            if isinstance(exc, Exception):
                raise AppStartupError(f"cannot start: {type(exc).__name__}") from exc
            raise
        self.sessions = SessionStore(
            idle_timeout_s=cfg.idle_timeout_s,
            absolute_timeout_s=cfg.absolute_timeout_s,
            clock=clock,
        )
        self.throttle = LoginThrottle(
            max_failures=cfg.max_failed_logins, lockout_s=cfg.lockout_s, clock=clock
        )
        self.problems: list[str] = []

    def close(self) -> None:
        if self._store is not None:
            self._store.close()
            self._store = None

    def _check_directory(self) -> None:
        for rid in self.directory.ids():
            if is_model_identity(rid):
                raise AppStartupError("a model identity is enrolled as a reviewer")
            if self.cfg.production and self.directory.is_synthetic(rid):
                raise AppStartupError("synthetic/demo reviewers are refused in production mode")
        if self.directory.production != self.cfg.production:
            raise AppStartupError("directory and application disagree about production mode")

    # ---- audit ---------------------------------------------------------------------------

    def audit_event(
        self,
        kind: str,
        outcome: str,
        *,
        reviewer_id: str = "",
        package_id: str = "",
        action: str = "",
        codes: tuple[str, ...] = (),
        extra: Mapping[str, str | int | bool] | None = None,
    ) -> None:
        """Append an audit record (UTC time is added by the log). NEVER pass secrets here."""
        rid = reviewer_id if REVIEWER_ID_RE.match(reviewer_id) else "<invalid-id>"
        detail: dict[str, str | int | bool] = {"reviewer_id": rid, "action": action}
        if package_id:
            detail["package_id"] = package_id if ID_RE.match(package_id) else "<invalid-id>"
        detail.update(extra or {})
        self.audit.append(
            AuditEvent(kind=f"reviewer_app.{kind}", outcome=outcome, rule_ids=codes, detail=detail)
        )

    # ---- authentication ------------------------------------------------------------------

    def _key_path(self, reviewer_id: str) -> Path | None:
        slug = reviewer_slug(reviewer_id)
        for suffix in (".key.json", ".pem"):
            p = self.cfg.keys_dir / f"{slug}{suffix}"
            if p.is_file():
                return p
        return None

    def _unlock_key(self, reviewer_id: str, passphrase: str) -> ReviewerKey:
        """Unlock the reviewer's OWN key and prove it matches the enrolled public key.
        Every failure is the same undifferentiated :class:`AuthFailed`."""
        path = self._key_path(reviewer_id) if REVIEWER_ID_RE.match(reviewer_id) else None
        enrolled = (
            path is not None
            and not is_model_identity(reviewer_id)
            and self.directory.is_enrolled(reviewer_id)
            and not self.directory.is_revoked(reviewer_id)
            and not (self.cfg.production and self.directory.is_synthetic(reviewer_id))
        )
        if not enrolled or path is None:
            hashlib.scrypt(b"x", salt=b"y" * 16, n=2**14, r=8, p=1, maxmem=64 * 1024 * 1024)
            raise AuthFailed("invalid credentials")
        try:
            key = load_key(path, passphrase.encode("utf-8"))
        except KeyUnlockError as exc:
            raise AuthFailed("invalid credentials") from exc
        challenge = LOGIN_CHALLENGE + os.urandom(16)
        if not self.directory.verify(reviewer_id, challenge, key.sign(challenge)):
            raise AuthFailed("invalid credentials")  # key file does not match the enrolment
        return key

    def login(self, reviewer_id: str, passphrase: str) -> LoginResult:
        rid = reviewer_id.strip()
        with self._lock:
            if self.throttle.is_locked(rid):
                self.audit_event("login", "locked", reviewer_id=rid, action="login")
                return LoginResult(error="locked")
            try:
                key = self._unlock_key(rid, passphrase)
            except AuthFailed:
                locked = self.throttle.record_failure(rid)
                self.audit_event(
                    "login",
                    "locked" if locked else "failed",
                    reviewer_id=rid,
                    action="login",
                    codes=("LOGIN_REFUSED",),
                )
                return LoginResult(error="locked" if locked else "invalid")
            del key  # the key is NOT kept: signing re-unlocks it from the passphrase each time
            self.throttle.record_success(rid)
            token, session = self.sessions.create(rid, "reviewer")
            self.audit_event("login", "ok", reviewer_id=rid, action="login")
            return LoginResult(token=token, session=session)

    def logout(self, token: str | None, session: Session | None) -> None:
        self.sessions.destroy(token)
        if session is not None:
            self.audit_event("logout", "ok", reviewer_id=session.reviewer_id, action="logout")

    def _signing_key(self, session: Session, passphrase: str) -> ReviewerKey:
        rid = session.reviewer_id
        if self.throttle.is_locked(rid):
            self.sessions.destroy_for(rid)
            raise Locked("locked")
        try:
            key = self._unlock_key(rid, passphrase)
        except AuthFailed:
            if self.throttle.record_failure(rid):
                self.sessions.destroy_for(rid)  # lockout ends this reviewer's sessions
                raise Locked("locked") from None
            raise
        self.throttle.record_success(rid)
        return key

    # ---- reading -------------------------------------------------------------------------

    def load_packages(self) -> list[ReviewPackage]:
        pkgs, self.problems = load_packages(self.cfg.packages_dir, self.retriever)
        return pkgs

    def package(self, package_id: str) -> ReviewPackage | None:
        if not ID_RE.match(package_id):
            return None
        return next((p for p in self.load_packages() if p.package_id == package_id), None)

    def _answer_views(self) -> dict[str, list[AnswerView]]:
        by_pkg: dict[str, str] = {}
        for d in self.workspace._decisions:
            if d.kind is DecisionKind.APPROVE and d.answer_id:
                by_pkg[d.answer_id] = d.candidate_id
        revs = self.library.revocations()
        entries = self.library.entries()
        latest: dict[str, int] = {}
        for e in entries:
            latest[e.answer_id] = max(latest.get(e.answer_id, 0), e.version)
        out: dict[str, list[AnswerView]] = {}
        for e in entries:
            rev = next(
                (
                    r
                    for r in revs
                    if r.answer_id == e.answer_id and (r.version is None or r.version == e.version)
                ),
                None,
            )
            state: Literal["LIVE", "SUPERSEDED", "REVOKED"] = (
                "REVOKED" if rev else "SUPERSEDED" if e.version != latest[e.answer_id] else "LIVE"
            )
            payload = e.signing_payload()
            view = AnswerView(
                entry=e,
                state=state,
                revocation=rev,
                signature_ok=self.directory.verify(e.reviewer_id, payload, e.signature),
                key_revoked=self.directory.is_revoked(e.reviewer_id),
                package_id=by_pkg.get(e.answer_id, ""),
            )
            out.setdefault(e.answer_id, []).append(view)
        return out

    def answers_for_package(self, package_id: str) -> list[AnswerView]:
        return [
            v
            for views in self._answer_views().values()
            for v in views
            if v.package_id == package_id
        ]

    @staticmethod
    def _status(decisions: list[ReviewDecision], answers: list[AnswerView]) -> PackageStatus:
        if any(a.state == "LIVE" for a in answers):
            return PackageStatus.APPROVED
        if answers:
            return PackageStatus.REVOKED
        non_note = [d for d in decisions if d.kind is not DecisionKind.NOTE]
        if non_note and non_note[-1].kind is DecisionKind.REJECT:
            return PackageStatus.REJECTED
        if non_note and non_note[-1].kind is DecisionKind.REQUEST_RESEARCH:
            return PackageStatus.RESEARCH_REQUESTED
        return PackageStatus.NEW

    def list_rows(self, flt: Filters | None = None) -> list[PackageRow]:
        flt = flt or Filters()
        views = self._answer_views()
        rows: list[PackageRow] = []
        for pkg in self.load_packages():
            answers = [v for vs in views.values() for v in vs if v.package_id == pkg.package_id]
            status = self._status(self.workspace.decisions_for(pkg.package_id), answers)
            if flt.status and status.value != flt.status:
                continue
            if flt.topic and pkg.topic != flt.topic:
                continue
            if flt.language and pkg.language != flt.language:
                continue
            live = next((a for a in answers if a.state == "LIVE"), None)
            rows.append(PackageRow(pkg, status, live))
        return rows

    def detail(self, package_id: str, session: Session | None = None) -> PackageDetail | None:
        pkg = self.package(package_id)
        if pkg is None:
            return None
        answers = sorted(self.answers_for_package(package_id), key=lambda a: a.entry.version)
        decisions = self.workspace.decisions_for(package_id)
        _aid, version, _sup = self._next_slot(package_id)
        can_sign = bool(
            session
            and session.role == "reviewer"
            and self.directory.authorized_for(session.reviewer_id, pkg.topic)
        )
        return PackageDetail(
            pkg=pkg,
            status=self._status(decisions, answers),
            answers=answers,
            decisions=decisions,
            next_version=version,
            disagreement=bool(self.workspace.disagreements(package_id)),
            can_sign=can_sign,
            corpus_available=self.corpus_available,
            must_define=pkg.reviewer_must_define,
        )

    def answers_overview(self) -> list[list[AnswerView]]:
        return [
            sorted(v, key=lambda a: a.entry.version)
            for _, v in sorted(self._answer_views().items())
        ]

    def answer_history(self, answer_id: str) -> list[AnswerView]:
        if not ID_RE.match(answer_id):
            return []
        return sorted(self._answer_views().get(answer_id, []), key=lambda a: a.entry.version)

    def topics(self) -> list[str]:
        return sorted({p.topic for p in self.load_packages()})

    # ---- answer slots (versioning) -------------------------------------------------------

    def _next_slot(self, package_id: str) -> tuple[str, int, int | None]:
        """(answer_id, version, supersedes) for the next approval of this package.

        A new version of a live/superseded answer continues the same id. If an answer was
        revoked for ALL versions (``version=None``) the id is dead forever (library semantics),
        so a later re-approval gets a fresh id."""
        ids = [
            d.answer_id
            for d in self.workspace.decisions_for(package_id)
            if d.kind is DecisionKind.APPROVE and d.answer_id
        ]
        if not ids:
            return package_id, 1, None
        base = ids[-1]
        fully_revoked = any(
            r.answer_id == base and r.version is None for r in self.library.revocations()
        )
        latest = max((e.version for e in self.library.entries() if e.answer_id == base), default=0)
        if latest and not fully_revoked:
            return base, latest + 1, latest
        n = len(set(ids)) + 1
        while self.library.get(f"{package_id}.r{n}") is not None:
            n += 1
        return f"{package_id}.r{n}", 1, None

    # ---- shared guards -------------------------------------------------------------------

    def _refuse(self, session: Session, action: str, package_id: str, code: str) -> ActionResult:
        self.audit_event(
            "decision",
            "refused",
            reviewer_id=session.reviewer_id,
            package_id=package_id,
            action=action,
            codes=(code,),
        )
        return ActionResult(ok=False, refused=code)

    def _guard(
        self, session: Session, action: str, package_id: str, topic: str
    ) -> ActionResult | None:
        """Role / identity / authorisation checks common to every signed action."""
        if session.role != "reviewer":
            return self._refuse(session, action, package_id, "ROLE_CANNOT_SIGN")
        rid = session.reviewer_id
        if (
            is_model_identity(rid)
            or not self.directory.is_enrolled(rid)
            or self.directory.is_revoked(rid)
        ):
            return self._refuse(session, action, package_id, "REVIEWER_NOT_ENROLLED")
        if self.cfg.production and self.directory.is_synthetic(rid):
            return self._refuse(session, action, package_id, "SYNTHETIC_IN_PRODUCTION")
        if not self.directory.authorized_for(rid, topic):
            return self._refuse(session, action, package_id, "NOT_AUTHORISED_FOR_TOPIC")
        return None

    def _sign_failure(
        self, session: Session, action: str, package_id: str, exc: AuthFailed
    ) -> ActionResult:
        code = "LOCKED" if isinstance(exc, Locked) else "PASSPHRASE_REFUSED"
        self.audit_event(
            "decision",
            "refused",
            reviewer_id=session.reviewer_id,
            package_id=package_id,
            action=action,
            codes=(code,),
        )
        if isinstance(exc, Locked):
            return ActionResult(ok=False, refused="LOCKED")
        return ActionResult(ok=False, errors=(FormError("passphrase_wrong", "passphrase"),))

    @staticmethod
    def _reason(form: Form, key: str, errors: list[FormError]) -> str:
        r = " ".join(form.get(key, "").split())
        if not MIN_REASON_CHARS <= len(r) <= MAX_REASON_CHARS:
            errors.append(FormError("reason_length", key))
        return r

    # ---- reject / research ---------------------------------------------------------------

    def reject(self, session: Session, package_id: str, form: Form) -> ActionResult:
        return self._simple_decision(session, package_id, form, "reject")

    def request_research(self, session: Session, package_id: str, form: Form) -> ActionResult:
        return self._simple_decision(session, package_id, form, "research")

    def _simple_decision(
        self, session: Session, package_id: str, form: Form, action: Literal["reject", "research"]
    ) -> ActionResult:
        with self._lock:
            pkg = self.package(package_id)
            if pkg is None:
                return ActionResult(ok=False, refused="NOT_FOUND")
            refused = self._guard(session, action, package_id, pkg.topic)
            if refused:
                return refused
            errors: list[FormError] = []
            reason = self._reason(form, "reason", errors)
            detail = self.detail(package_id, session)
            if detail is not None and detail.status is PackageStatus.APPROVED:
                errors.append(FormError("already_approved", "reason"))
            if not form.get("passphrase"):
                errors.append(FormError("passphrase_required", "passphrase"))
            if errors:
                return ActionResult(ok=False, errors=tuple(errors))
            self.audit_event(
                "decision",
                "attempt",
                reviewer_id=session.reviewer_id,
                package_id=package_id,
                action=action,
            )
            try:
                key = self._signing_key(session, form["passphrase"])
            except AuthFailed as exc:
                return self._sign_failure(session, action, package_id, exc)
            try:
                if action == "reject":
                    self.workspace.reject(package_id, session.reviewer_id, key, reason, _today())
                else:
                    self.workspace.request_research(
                        package_id, session.reviewer_id, key, reason, _today()
                    )
            except (ReviewWorkspaceError, ReviewedLibraryError, ValidationError):
                return self._refuse(session, action, package_id, "SIGNATURE_OR_RECORD_REFUSED")
            finally:
                del key
            self.audit_event(
                "decision",
                "ok",
                reviewer_id=session.reviewer_id,
                package_id=package_id,
                action=action,
            )
            return ActionResult(ok=True, redirect=f"/packages/{package_id}?done={action}")

    # ---- approve (scoped) ----------------------------------------------------------------

    @staticmethod
    def _lines(raw: str, errors: list[FormError], field_name: str) -> list[str]:
        out: list[str] = []
        for ln in raw.replace("\r", "").split("\n"):
            s = " ".join(ln.split())
            if not s:
                continue
            if len(s) > 300 or any(ord(c) < 32 for c in s):
                errors.append(FormError("line_invalid", field_name))
                return []
            out.append(s)
        if len(out) > 50:
            errors.append(FormError("too_many_items", field_name))
            return []
        return out

    def _parse_scope(
        self, pkg: ReviewPackage, form: Form, errors: list[FormError]
    ) -> ScopeSpec | None:
        sets: dict[str, frozenset[str]] = {}
        for f in (
            "traditions",
            "communities",
            "primary_authorities",
            "topic_authorities",
            "required_customs",
            "excluded_customs",
        ):
            try:
                sets[f] = frozenset(parse_lines(form.get(f, "")))
            except ValueError:
                errors.append(FormError("line_invalid", f))
                sets[f] = frozenset()
        required: list[CircumstanceRule] = []
        for ln in self._lines(
            form.get("required_circumstances", ""), errors, "required_circumstances"
        ):
            key, sep, vals = ln.partition(":")
            allowed = [v.strip() for v in vals.split(",") if v.strip()]
            if not sep or not key.strip() or not allowed:
                errors.append(FormError("circumstance_format", "required_circumstances", ln[:60]))
                continue
            required.append(CircumstanceRule(key=key.strip(), allowed=frozenset(allowed)))
        excluded: list[tuple[str, str]] = []
        for ln in self._lines(
            form.get("excluded_circumstances", ""), errors, "excluded_circumstances"
        ):
            key, sep, val = ln.partition("=")
            if not sep or not key.strip() or not val.strip():
                errors.append(FormError("excluded_format", "excluded_circumstances", ln[:60]))
                continue
            excluded.append((key.strip(), val.strip()))
        exceptions: list[ExceptionRule] = []
        for ln in self._lines(form.get("exceptions", ""), errors, "exceptions"):
            parts = [p.strip() for p in ln.split("|")]
            key, sep, val = parts[0].partition("=")
            if not sep or not key.strip() or not val.strip() or len(parts) > 3:
                errors.append(FormError("exception_format", "exceptions", ln[:60]))
                continue
            note = parts[1] if len(parts) > 1 else ""
            must_ask = not (len(parts) > 2 and parts[2].casefold() == "noask")
            exceptions.append(
                ExceptionRule(
                    key=key.strip(), value=val.strip(), note=note[:300], must_ask=must_ask
                )
            )
        policy = self.cfg.authority_policy_version or pkg.proposed_scope.authority_policy_version
        if not policy:
            errors.append(FormError("policy_version_missing", "authority_policy_version"))
            return None
        try:
            return ScopeSpec(
                topic=pkg.topic,
                **sets,
                required_circumstances=tuple(required),
                excluded_circumstances=tuple(excluded),
                exceptions=tuple(exceptions),
                authority_policy_version=policy,
            )
        except ValidationError as exc:
            msg = str(exc.errors()[0].get("msg", ""))
            code = "scope_tradition_only" if "tradition label" in msg else "scope_invalid"
            errors.append(FormError(code, "communities"))
            return None

    def approve(self, session: Session, package_id: str, form: Form) -> ActionResult:
        with self._lock:
            pkg = self.package(package_id)
            if pkg is None:
                return ActionResult(ok=False, refused="NOT_FOUND")
            refused = self._guard(session, "approve", package_id, pkg.topic)
            if refused:
                return refused
            errors: list[FormError] = []
            answer_id, version, supersedes = self._next_slot(package_id)
            if form.get("expected_version", "") != str(version):
                errors.append(FormError("stale_version", "answer_text"))
            text = form.get("answer_text", "").replace("\r\n", "\n").strip()
            if not text or len(text) > MAX_ANSWER_CHARS:
                errors.append(FormError("answer_length", "answer_text"))
            drafts = [c.text for c in pkg.draft_components]
            joined = [" ".join(drafts), "\n".join(drafts), "\n\n".join(drafts)]
            if text and _norm(text) in {_norm(d) for d in [*drafts, *joined]}:
                errors.append(FormError("unchanged_draft", "answer_text"))
            if form.get("own_words") != "on":
                errors.append(FormError("own_words_required", "own_words"))
            try:
                variant_lines = parse_lines(form.get("variants", ""), max_len=300)
            except ValueError:
                variant_lines = ()
                errors.append(FormError("line_invalid", "variants"))
            if not variant_lines:
                errors.append(FormError("variants_required", "variants"))
            scope = self._parse_scope(pkg, form, errors)
            evidence: list[tuple[str, str, str]] = []
            for i, src in enumerate(pkg.sources):
                if form.get(f"use_{i}") != "on":
                    continue
                if src.integrity == "hash-mismatch":
                    errors.append(FormError("source_integrity", f"use_{i}"))
                    continue
                quote = form.get(f"quote_{i}", "").replace("\r\n", "\n").strip()
                if not quote:
                    errors.append(FormError("quote_missing", f"quote_{i}"))
                    continue
                evidence.append((src.ref, src.version_title, quote))
            if not evidence and not any(e.field.startswith(("quote_", "use_")) for e in errors):
                errors.append(FormError("no_evidence", "use_0"))
            synthetic = pkg.synthetic or self.directory.is_synthetic(session.reviewer_id)
            if synthetic and self.cfg.production:
                return self._refuse(session, "approve", package_id, "SYNTHETIC_IN_PRODUCTION")
            if not form.get("passphrase"):
                errors.append(FormError("passphrase_required", "passphrase"))
            answer: ReviewedAnswer | None = None
            if scope is not None and not errors:
                try:
                    answer = self.workspace.build_answer(
                        answer_id=answer_id,
                        version=version,
                        canonical_question=pkg.question,
                        variants=frozenset(question_fingerprint(v) for v in variant_lines),
                        text=text,
                        scope=scope,
                        evidence=evidence,
                        reviewer_id=session.reviewer_id,
                        review_date=_today(),
                        supersedes=supersedes,
                        synthetic=synthetic,
                    )
                except ReviewWorkspaceError:
                    errors.append(FormError("evidence_not_verbatim", "use_0"))
                except ValidationError as exc:
                    errors.append(
                        FormError("record_invalid", "answer_text", str(exc.error_count()))
                    )
            if errors or answer is None:
                return ActionResult(ok=False, errors=tuple(errors))
            self.audit_event(
                "decision",
                "attempt",
                reviewer_id=session.reviewer_id,
                package_id=package_id,
                action="approve",
                extra={"answer_id": answer_id, "version": version},
            )
            try:
                key = self._signing_key(session, form["passphrase"])
            except AuthFailed as exc:
                return self._sign_failure(session, "approve", package_id, exc)
            try:
                # Pre-flight (nothing persisted yet): the key must be the ENROLLED key of this
                # reviewer, who must be authorised for the topic. Fail BEFORE the first write.
                probe = answer.model_copy(update={"signature": key.sign(answer.signing_payload())})
                if not self.directory.verify(
                    session.reviewer_id, probe.signing_payload(), probe.signature
                ):
                    return self._refuse(
                        session, "approve", package_id, "SIGNATURE_NOT_ENROLLED_KEY"
                    )
                note = " ".join(form.get("note", "").split())[:400]
                self.workspace.approve(package_id, answer, key, reason=note)
            except (ReviewWorkspaceError, ReviewedLibraryError, ValidationError):
                return self._refuse(session, "approve", package_id, "SIGNATURE_OR_RECORD_REFUSED")
            finally:
                del key
            self.audit_event(
                "decision",
                "ok",
                reviewer_id=session.reviewer_id,
                package_id=package_id,
                action="approve",
                extra={"answer_id": answer_id, "version": version},
            )
            return ActionResult(
                ok=True, redirect=f"/packages/{package_id}?done=approve&v={version}"
            )

    # ---- revoke --------------------------------------------------------------------------

    def revoke(self, session: Session, answer_id: str, form: Form) -> ActionResult:
        with self._lock:
            history = self.answer_history(answer_id)
            if not history:
                return ActionResult(ok=False, refused="NOT_FOUND")
            topic = history[-1].entry.scope.topic
            package_id = history[-1].package_id
            refused = self._guard(session, "revoke", package_id or answer_id, topic)
            if refused:
                return refused
            if not self.directory.can_revoke(session.reviewer_id):
                return self._refuse(
                    session, "revoke", package_id or answer_id, "REVOKE_NOT_PERMITTED"
                )
            errors: list[FormError] = []
            reason = self._reason(form, "reason", errors)
            which = form.get("which", "")
            version: int | None = None
            if which == "all":
                if all(h.state == "REVOKED" for h in history):
                    errors.append(FormError("already_revoked", "which"))
            elif which == "version":
                try:
                    version = int(form.get("version", ""))
                except ValueError:
                    errors.append(FormError("version_invalid", "version"))
                else:
                    target = next((h for h in history if h.entry.version == version), None)
                    if target is None:
                        errors.append(FormError("version_invalid", "version"))
                    elif target.state == "REVOKED":
                        errors.append(FormError("already_revoked", "which"))
            else:
                errors.append(FormError("version_invalid", "which"))
            if not form.get("passphrase"):
                errors.append(FormError("passphrase_required", "passphrase"))
            if errors:
                return ActionResult(ok=False, errors=tuple(errors))
            self.audit_event(
                "decision",
                "attempt",
                reviewer_id=session.reviewer_id,
                package_id=package_id,
                action="revoke",
                extra={"answer_id": answer_id},
            )
            try:
                key = self._signing_key(session, form["passphrase"])
            except AuthFailed as exc:
                return self._sign_failure(session, "revoke", package_id, exc)
            try:
                self.workspace.revoke(
                    answer_id, version, session.reviewer_id, key, reason, _today()
                )
            except (ReviewWorkspaceError, ReviewedLibraryError, ValidationError):
                return self._refuse(session, "revoke", package_id, "SIGNATURE_OR_RECORD_REFUSED")
            finally:
                del key
            self.audit_event(
                "decision",
                "ok",
                reviewer_id=session.reviewer_id,
                package_id=package_id,
                action="revoke",
                extra={"answer_id": answer_id, "version": version or 0},
            )
            return ActionResult(ok=True, redirect=f"/answers/{answer_id}?done=revoke")
