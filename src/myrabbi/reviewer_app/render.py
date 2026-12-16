# ruff: noqa: E501
"""Server-rendered HTML. EVERY dynamic value goes through :func:`e` (``html.escape``); source
passages, questions, draft text and reviewer-typed text are all untrusted. There are no inline
scripts, no inline styles and no external resources (see the Content-Security-Policy)."""

from __future__ import annotations

import html
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from urllib.parse import quote, urlencode

from myrabbi.retrieval.engine import injection_flags
from myrabbi.review.models import ReviewDecision
from myrabbi.reviewed.models import ReviewedAnswer
from myrabbi.reviewer_app.i18n import LANGS, Translator, direction
from myrabbi.reviewer_app.models import ReviewPackage, SourceRef, join_lines, text_dir
from myrabbi.reviewer_app.security import Session
from myrabbi.reviewer_app.service import (
    AnswerView,
    FormError,
    PackageDetail,
    PackageRow,
    PackageStatus,
)


def e(value: object) -> str:
    return html.escape(str(value), quote=True)


@dataclass(slots=True)
class Ctx:
    t: Translator
    session: Session | None
    demo: bool
    production: bool
    path_with_query: str
    idle_seconds: int = 0
    demo_hint: str = ""

    @property
    def lang(self) -> str:
        return self.t.lang

    def lang_url(self, lang: str) -> str:
        path, _, query = self.path_with_query.partition("?")
        pairs = [
            (k, v) for k, _, v in (p.partition("=") for p in query.split("&") if p) if k != "lang"
        ]
        return path + "?" + urlencode([*pairs, ("lang", lang)])


# ---- building blocks ----------------------------------------------------------------------


def layout(ctx: Ctx, title: str, body: str, *, show_nav: bool = True) -> str:
    t = ctx.t
    nav = ""
    who = ""
    if show_nav and ctx.session is not None:
        nav = (
            f'<nav aria-label="{t("nav.label")}">'
            f'<a href="/packages">{t("nav.packages")}</a>'
            f'<a href="/answers">{t("nav.answers")}</a></nav>'
        )
        who = (
            f'<div class="who" data-idle-seconds="{int(ctx.idle_seconds)}">'
            f"<span>{t('nav.signed_in_as')} <bdi>{e(ctx.session.reviewer_id)}</bdi></span>"
            f'<span class="meta">{t("nav.idle_left")} <span class="countdown"></span></span>'
            f'<form method="post" action="/logout"><input type="hidden" name="csrf" '
            f'value="{e(ctx.session.csrf)}"><button type="submit" class="secondary">'
            f"{t('nav.logout')}</button></form></div>"
        )
    langs = " ".join(
        f'<a href="{e(ctx.lang_url(code))}" hreflang="{code}" lang="{code}"'
        f"{' aria-current="true"' if code == ctx.lang else ''}>{t('lang.' + code)}</a>"
        for code in LANGS
    )
    demo = (
        f'<div class="banner demo" role="note"><strong>{t("banner.demo")}</strong>'
        f"<small>{t('banner.demo_detail')}</small></div>"
        if ctx.demo
        else ""
    )
    return (
        f'<!doctype html><html lang="{ctx.lang}" dir="{direction(ctx.lang)}"><head>'
        '<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex,nofollow">'
        f"<title>{e(title)} — {t('app.name')}</title>"
        '<link rel="icon" href="data:,"><link rel="stylesheet" href="/static/app.css">'
        '<script src="/static/app.js" defer></script></head><body>'
        f'<a class="skip" href="#main">{t("nav.skip")}</a>'
        f'<header class="top"><a class="brand" href="/">{t("app.name")}</a>{nav}'
        f'<span class="langs">{langs}</span>{who}</header>'
        f'{demo}<main id="main" tabindex="-1">{body}</main>'
        f"<footer><p>{t('footer.notice')}</p></footer></body></html>"
    )


def draft_banner(t: Translator, *, extra: str = "") -> str:
    return (
        f'<div class="banner" role="note" data-banner="engineering-draft">'
        f"<strong>{t('banner.draft')}</strong><small>{t('banner.draft_detail')}{extra}</small></div>"
    )


def status_chip(t: Translator, status: PackageStatus) -> str:
    cls = {
        PackageStatus.APPROVED: "ok",
        PackageStatus.REJECTED: "bad",
        PackageStatus.REVOKED: "bad",
    }.get(status, "draft")
    return f'<span class="chip {cls}">{t("status." + status.value)}</span>'


def _errors_block(t: Translator, errors: Sequence[FormError]) -> str:
    if not errors:
        return ""
    items = "".join(
        f'<li><a href="#f-{e(er.field)}">{t("err." + er.code)}</a>'
        f"{(' — ' + e(er.detail)) if er.detail else ''}</li>"
        for er in errors
    )
    return (
        f'<div class="errors" role="alert" id="errors"><strong>{t("err.title")}</strong>'
        f"<p>{t('err.nothing_saved')}</p><ul>{items}</ul></div>"
    )


def _field_err(t: Translator, errors: Sequence[FormError], name: str) -> str:
    return "".join(
        f'<p class="field-error">{t("err." + er.code)}</p>' for er in errors if er.field == name
    )


def _dir_attr(text: str) -> str:
    return f'dir="{text_dir(text)}"'


# ---- login --------------------------------------------------------------------------------


def login_page(ctx: Ctx, csrf: str, *, error: str = "", reviewer_id: str = "") -> str:
    t = ctx.t
    err = ""
    if error:
        err = f'<div class="errors" role="alert"><strong>{t("login.err." + error)}</strong></div>'
    hint = ""
    if ctx.demo_hint:
        hint = (
            f'<div class="banner demo"><strong>{t("login.demo_hint")}</strong>'
            f"<small>{t('login.demo_creds', hint=ctx.demo_hint)}</small></div>"
        )
    body = (
        f'<div class="login card"><h1>{t("login.title")}</h1>'
        f'<p class="meta">{t("login.intro")}</p>{hint}{err}'
        '<form method="post" action="/login" autocomplete="off">'
        f'<input type="hidden" name="csrf" value="{e(csrf)}">'
        f'<label for="f-reviewer_id">{t("login.reviewer_id")}</label>'
        f'<input type="text" id="f-reviewer_id" name="reviewer_id" value="{e(reviewer_id)}" '
        'required maxlength="80" autocapitalize="off" spellcheck="false" dir="ltr">'
        f'<label for="f-passphrase">{t("login.passphrase")}</label>'
        '<input type="password" id="f-passphrase" name="passphrase" required maxlength="256" '
        'autocomplete="off" dir="ltr">'
        f'<p class="hint">{t("login.passphrase_hint")}</p>'
        f'<p><button type="submit">{t("login.submit")}</button></p></form></div>'
    )
    return layout(ctx, t.raw("login.title"), body, show_nav=False)


# ---- package list -------------------------------------------------------------------------


def packages_page(
    ctx: Ctx,
    rows: Sequence[PackageRow],
    *,
    topics: Sequence[str],
    flt: Mapping[str, str],
    problems: Sequence[str],
) -> str:
    t = ctx.t

    def opt(value: str, label: str, current: str) -> str:
        sel = " selected" if value == current else ""
        return f'<option value="{e(value)}"{sel}>{e(label)}</option>'

    statuses = "".join(
        opt(s.value, t.raw("status." + s.value), flt.get("status", "")) for s in PackageStatus
    )
    topic_opts = "".join(opt(x, x, flt.get("topic", "")) for x in topics)
    lang_opts = "".join(opt(code, t.raw("lang." + code), flt.get("plang", "")) for code in LANGS)
    filters = (
        f'<form class="filters card" method="get" action="/packages" role="search" '
        f'aria-label="{t("list.filters")}">'
        f'<div><label for="f-status">{t("list.status")}</label><select id="f-status" name="status">'
        f'<option value="">{t("list.any")}</option>{statuses}</select></div>'
        f'<div><label for="f-topic">{t("list.topic")}</label><select id="f-topic" name="topic">'
        f'<option value="">{t("list.any")}</option>{topic_opts}</select></div>'
        f'<div><label for="f-plang">{t("list.language")}</label><select id="f-plang" name="plang">'
        f'<option value="">{t("list.any")}</option>{lang_opts}</select></div>'
        f'<div><button type="submit">{t("list.apply")}</button></div></form>'
    )
    probs = ""
    if problems:
        items = "".join(f"<li>{e(p)}</li>" for p in problems)
        probs = (
            f'<div class="errors" role="alert"><strong>{t("list.problems")}</strong>'
            f"<ul>{items}</ul></div>"
        )
    if rows:
        trs = []
        for r in rows:
            p = r.pkg
            unsigned = r.status is not PackageStatus.APPROVED
            chips = status_chip(t, r.status)
            if unsigned:
                chips += f'<span class="chip draft">{t("banner.draft")}</span>'
            if p.synthetic or (r.live is not None and r.live.entry.synthetic):
                chips += f'<span class="chip demo">{t("chip.demo")}</span>'
            trs.append(
                "<tr>"
                f'<td data-label="{t("list.col.id")}"><a href="/packages/{quote(p.package_id)}">'
                f"<bdi>{e(p.package_id)}</bdi></a></td>"
                f'<td data-label="{t("list.col.question")}" {_dir_attr(p.question)}>{e(p.question)}</td>'
                f'<td data-label="{t("list.topic")}"><bdi>{e(p.topic)}</bdi></td>'
                f'<td data-label="{t("list.language")}"><bdi>{e(p.language)}</bdi></td>'
                f'<td data-label="{t("list.status")}">{chips}</td></tr>'
            )
        table = (
            f'<table class="list"><caption class="meta">{t("list.count", n=len(rows))}</caption>'
            f'<thead><tr><th scope="col">{t("list.col.id")}</th>'
            f'<th scope="col">{t("list.col.question")}</th><th scope="col">{t("list.topic")}</th>'
            f'<th scope="col">{t("list.language")}</th><th scope="col">{t("list.status")}</th>'
            f"</tr></thead><tbody>{''.join(trs)}</tbody></table>"
        )
    else:
        table = f'<p class="card">{t("list.empty")}</p>'
    body = f"<h1>{t('list.title')}</h1>{draft_banner(t)}{probs}{filters}{table}"
    return layout(ctx, t.raw("list.title"), body)


# ---- package detail -----------------------------------------------------------------------


def _source_card(t: Translator, i: int, s: SourceRef) -> str:
    flags = injection_flags(s.text) if s.text else ()
    integ = {
        "hash-ok": ("ok", "integrity.hash_ok"),
        "hash-mismatch": ("bad", "integrity.hash_mismatch"),
        "text-unavailable": ("draft", "integrity.unavailable"),
        "unchecked": ("draft", "integrity.unchecked"),
    }[s.integrity]
    warn = ""
    if flags:
        warn = (
            f'<div class="banner bad" role="alert"><strong>{t("source.flags")}</strong>'
            f"<small>{e(', '.join(flags))}</small></div>"
        )
    body = (
        f'<blockquote class="source" id="source-{i}" lang="{e(s.language)}" {_dir_attr(s.text)}>'
        f"{e(s.text)}</blockquote>"
        if s.text
        else f'<p class="meta">{t("source.no_text")}</p>'
    )
    return (
        f'<article class="card" aria-labelledby="src-h-{i}"><h3 id="src-h-{i}">'
        f"<bdi>{e(s.ref)}</bdi></h3>"
        f'<p class="meta"><bdi>{e(s.version_title)}</bdi> · <bdi>{e(s.language)}</bdi> · '
        f"{t('source.licence')}: <bdi>{e(s.license_label or '?')}</bdi> "
        f'<span class="chip {integ[0]}">{t(integ[1])}</span></p>'
        f'<p class="untrusted">{t("source.untrusted")}</p>{warn}{body}</article>'
    )


def _tuple_text(items: Sequence[str]) -> str:
    return ", ".join(items) if items else ""


def _scope_view(t: Translator, pkg: ReviewPackage) -> str:
    sc = pkg.proposed_scope
    rows = [
        ("scope.traditions", _tuple_text(sc.traditions)),
        ("scope.communities", _tuple_text(sc.communities)),
        ("scope.primary_authorities", _tuple_text(sc.primary_authorities)),
        ("scope.topic_authorities", _tuple_text(sc.topic_authorities)),
        ("scope.required_customs", _tuple_text(sc.required_customs)),
        ("scope.excluded_customs", _tuple_text(sc.excluded_customs)),
        (
            "scope.required_circumstances",
            "; ".join(f"{k}: {', '.join(v)}" for k, v in sc.required_circumstances),
        ),
        (
            "scope.excluded_circumstances",
            "; ".join(f"{k}={v}" for k, v in sc.excluded_circumstances),
        ),
        (
            "scope.exceptions",
            "; ".join(
                f"{x.key}={x.value}" + (f" ({x.note})" if x.note else "") for x in sc.exceptions
            ),
        ),
    ]
    dl = "".join(
        f'<dt>{t(k)}</dt><dd dir="auto">{e(v) if v else "<span class=meta>—</span>"}</dd>'
        for k, v in rows
    )
    return (
        f'<section aria-labelledby="h-scope"><h2 id="h-scope">{t("detail.scope")}</h2>'
        f'<p class="meta">{t("detail.scope_note")}</p><div class="card"><dl class="kv">{dl}</dl></div>'
        "</section>"
    )


def _answer_card(t: Translator, a: AnswerView, *, link: bool = False) -> str:
    en: ReviewedAnswer = a.entry
    state_cls = {"LIVE": "ok", "SUPERSEDED": "draft", "REVOKED": "bad"}[a.state]
    if not a.signature_ok:
        sig = f'<div class="banner bad" role="alert"><strong>{t("answer.sig_bad")}</strong></div>'
    else:
        sig = f'<p class="meta">{t("answer.sig_ok", who=en.reviewer_id, date=en.review_date)}</p>'
    demo = f'<span class="chip demo">{t("chip.demo")}</span>' if en.synthetic else ""
    rev = ""
    if a.revocation is not None:
        r = a.revocation
        scope_txt = (
            t.raw("answer.rev_all") if r.version is None else t.raw("answer.rev_v", v=r.version)
        )
        rev = (
            f'<div class="banner bad"><strong>{t("answer.revoked")}</strong>'
            f"<small>{e(scope_txt)} · <bdi>{e(r.reviewer_id)}</bdi> · {e(r.at)} · "
            f"<span {_dir_attr(r.reason)}>{e(r.reason)}</span></small></div>"
        )
    ev = "".join(
        f"<li><bdi>{e(p.citation.ref)}</bdi> — <bdi>{e(p.citation.version_title)}</bdi>: "
        f"<q {_dir_attr(p.citation.quote)}>{e(p.citation.quote)}</q></li>"
        for p in en.evidence
    )
    sc = en.scope
    scope_bits = [
        (t.raw("scope.communities"), sorted(sc.communities)),
        (t.raw("scope.traditions"), sorted(sc.traditions)),
        (t.raw("scope.primary_authorities"), sorted(sc.primary_authorities)),
        (t.raw("scope.topic_authorities"), sorted(sc.topic_authorities)),
        (t.raw("scope.required_customs"), sorted(sc.required_customs)),
        (t.raw("scope.excluded_customs"), sorted(sc.excluded_customs)),
    ]
    dl = "".join(
        f'<dt>{e(k)}</dt><dd dir="auto">{e(", ".join(v))}</dd>' for k, v in scope_bits if v
    )
    for rule in sc.required_circumstances:
        dl += f"<dt>{t('scope.required_circumstances')}</dt><dd>{e(rule.key)}: {e(', '.join(sorted(rule.allowed)))}</dd>"
    for k, v in sc.excluded_circumstances:
        dl += f"<dt>{t('scope.excluded_circumstances')}</dt><dd>{e(k)}={e(v)}</dd>"
    for x in sc.exceptions:
        dl += f"<dt>{t('scope.exceptions')}</dt><dd>{e(x.key)}={e(x.value)} {e(x.note)}</dd>"
    title = (
        f'<a href="/answers/{quote(en.answer_id)}"><bdi>{e(en.answer_id)}</bdi></a>'
        if link
        else f"<bdi>{e(en.answer_id)}</bdi>"
    )
    return (
        f'<article class="card"><h3>{title} · {t("answer.version", v=en.version)} '
        f'<span class="chip {state_cls}">{t("answer.state." + a.state)}</span>{demo}</h3>'
        f"{sig}{rev}"
        f'<p class="meta">{t("answer.reviewer_text")}</p>'
        f'<div class="drafttext" {_dir_attr(en.text)} data-origin="reviewer">{e(en.text)}</div>'
        f'<h4>{t("detail.scope")}</h4><dl class="kv">{dl}</dl>'
        f"<h4>{t('answer.evidence')}</h4><ul>{ev}</ul></article>"
    )


def _decision_row(t: Translator, d: ReviewDecision) -> str:
    return (
        f"<li><bdi>{e(d.decision_id)}</bdi>: {t('decision.kind.' + d.kind.value)} · "
        f"<bdi>{e(d.reviewer_id)}</bdi> · {e(d.at)}"
        + (f" · <span {_dir_attr(d.reason)}>{e(d.reason)}</span>" if d.reason else "")
        + "</li>"
    )


def _text_input(
    t: Translator,
    errors: Sequence[FormError],
    values: Mapping[str, str],
    name: str,
    label_key: str,
    *,
    hint_key: str = "",
    rows: int = 4,
    tall: bool = False,
) -> str:
    cls = ' class="tall"' if tall else ""
    hint = f'<p class="hint" id="h-{name}">{t(hint_key)}</p>' if hint_key else ""
    desc = f' aria-describedby="h-{name}"' if hint_key else ""
    return (
        f'<label for="f-{name}">{t(label_key)}</label>{hint}'
        f'<textarea id="f-{name}" name="{name}" rows="{rows}"{cls}{desc} dir="auto">'
        f"{e(values.get(name, ''))}</textarea>{_field_err(t, errors, name)}"
    )


def _approve_defaults(d: PackageDetail) -> dict[str, str]:
    pkg = d.pkg
    sc = pkg.proposed_scope
    drafts = "\n\n".join(c.text for c in pkg.draft_components)
    vals = {
        "answer_text": drafts,
        "variants": join_lines(pkg.all_variants),
        "traditions": join_lines(sc.traditions),
        "communities": join_lines(sc.communities),
        "primary_authorities": join_lines(sc.primary_authorities),
        "topic_authorities": join_lines(sc.topic_authorities),
        "required_customs": join_lines(sc.required_customs),
        "excluded_customs": join_lines(sc.excluded_customs),
        "required_circumstances": join_lines(
            [f"{k}: {', '.join(v)}" for k, v in sc.required_circumstances]
        ),
        "excluded_circumstances": join_lines([f"{k}={v}" for k, v in sc.excluded_circumstances]),
        "exceptions": join_lines(
            [
                f"{x.key}={x.value} | {x.note} | {'ask' if x.must_ask else 'noask'}"
                for x in sc.exceptions
            ]
        ),
    }
    for i, s in enumerate(pkg.sources):
        vals[f"quote_{i}"] = s.text if 0 < len(s.text) <= 2000 else ""
    return vals


def _approve_form(
    ctx: Ctx, d: PackageDetail, errors: Sequence[FormError], values: Mapping[str, str]
) -> str:
    t, pkg = ctx.t, d.pkg
    assert ctx.session is not None  # noqa: S101 - callers only render this for a session
    vals = {**_approve_defaults(d), **values} if values else _approve_defaults(d)
    ev = []
    for i, s in enumerate(pkg.sources):
        checked = " checked" if vals.get(f"use_{i}") == "on" else ""
        disabled = " disabled" if s.integrity == "hash-mismatch" else ""
        ev.append(
            f'<div class="evidence"><input type="checkbox" id="f-use_{i}" name="use_{i}"{checked}{disabled}>'
            f'<label class="inline" for="f-use_{i}"> {t("approve.cite")}: <bdi>{e(s.ref)}</bdi> — '
            f"<bdi>{e(s.version_title)}</bdi></label>"
            f'<label for="f-quote_{i}">{t("approve.quote")}</label>'
            f'<textarea id="f-quote_{i}" name="quote_{i}" rows="3" lang="{e(s.language)}" '
            f"{_dir_attr(s.text)}>{e(vals.get(f'quote_{i}', ''))}</textarea>"
            f'<button type="button" class="secondary" data-use-selection="f-quote_{i}">'
            f"{t('approve.use_selection')}</button>"
            f"{_field_err(t, errors, f'quote_{i}')}{_field_err(t, errors, f'use_{i}')}</div>"
        )
    evidence = (
        f'<fieldset><legend>{t("approve.evidence")}</legend><p class="hint">{t("approve.evidence_hint")}</p>'
        f"{''.join(ev) or '<p class=meta>' + t('source.none') + '</p>'}</fieldset>"
    )
    scope_fields = "".join(
        _text_input(t, errors, vals, name, "scope." + name, hint_key="approve.list_hint", rows=2)
        for name in (
            "traditions",
            "communities",
            "primary_authorities",
            "topic_authorities",
            "required_customs",
            "excluded_customs",
        )
    )
    scope_fields += _text_input(
        t,
        errors,
        vals,
        "required_circumstances",
        "scope.required_circumstances",
        hint_key="approve.circ_hint",
        rows=2,
    )
    scope_fields += _text_input(
        t,
        errors,
        vals,
        "excluded_circumstances",
        "scope.excluded_circumstances",
        hint_key="approve.excl_hint",
        rows=2,
    )
    scope_fields += _text_input(
        t, errors, vals, "exceptions", "scope.exceptions", hint_key="approve.exc_hint", rows=2
    )
    own = " checked" if vals.get("own_words") == "on" else ""
    return (
        f'<form method="post" action="/packages/{quote(pkg.package_id)}/approve" data-once '
        f'aria-labelledby="h-approve">'
        f'<input type="hidden" name="csrf" value="{e(ctx.session.csrf)}">'
        f'<input type="hidden" name="expected_version" value="{d.next_version}">'
        f'<h3 id="h-approve">{t("approve.title", v=d.next_version)}</h3>'
        f'<p class="meta">{t("approve.intro")}</p>'
        f'<div class="banner"><strong>{t("approve.own_words_banner")}</strong></div>'
        + _text_input(
            t,
            errors,
            vals,
            "answer_text",
            "approve.answer_text",
            hint_key="approve.answer_hint",
            rows=8,
            tall=True,
        )
        + _text_input(
            t,
            errors,
            vals,
            "variants",
            "approve.variants",
            hint_key="approve.variants_hint",
            rows=3,
        )
        + f"<fieldset><legend>{t('detail.scope')}</legend>"
        f'<p class="hint">{t("approve.scope_hint")}</p>{scope_fields}</fieldset>'
        + evidence
        + f'<p><input type="checkbox" id="f-own_words" name="own_words"{own}> '
        f'<label class="inline" for="f-own_words">{t("approve.own_words")}</label>'
        f"{_field_err(t, errors, 'own_words')}</p>"
        + _text_input(t, errors, vals, "note", "approve.note", rows=2)
        + f'<label for="f-passphrase">{t("sign.passphrase")}</label>'
        '<input type="password" id="f-passphrase" name="passphrase" autocomplete="off" required '
        'maxlength="256" dir="ltr">'
        f'<p class="hint">{t("sign.passphrase_hint")}</p>{_field_err(t, errors, "passphrase")}'
        f'<p><button type="submit">{t("approve.submit")}</button></p></form>'
    )


def _simple_form(
    ctx: Ctx,
    pkg_id: str,
    action: str,
    errors: Sequence[FormError],
    values: Mapping[str, str],
    *,
    danger: bool = False,
) -> str:
    t = ctx.t
    assert ctx.session is not None  # noqa: S101
    return (
        f'<form method="post" action="/packages/{quote(pkg_id)}/{action}" data-once '
        f'aria-labelledby="h-{action}"><input type="hidden" name="csrf" value="{e(ctx.session.csrf)}">'
        f'<h3 id="h-{action}">{t(action + ".title")}</h3><p class="meta">{t(action + ".intro")}</p>'
        + _text_input(t, errors, values, "reason", action + ".reason", rows=3)
        + f'<label for="f-passphrase-{action}">{t("sign.passphrase")}</label>'
        f'<input type="password" id="f-passphrase-{action}" name="passphrase" autocomplete="off" '
        'required maxlength="256" dir="ltr">'
        f'<p class="hint">{t("sign.passphrase_hint")}</p>{_field_err(t, errors, "passphrase")}'
        f'<p><button type="submit"{" class=danger" if danger else ""}>{t(action + ".submit")}</button></p>'
        "</form>"
    )


def _revoke_form(
    ctx: Ctx,
    answer_id: str,
    history: Sequence[AnswerView],
    errors: Sequence[FormError],
    values: Mapping[str, str],
) -> str:
    t = ctx.t
    assert ctx.session is not None  # noqa: S101
    opts = "".join(
        f'<option value="{h.entry.version}"{" selected" if values.get("version") == str(h.entry.version) else ""}>'
        f"{t('answer.version', v=h.entry.version)} — {t('answer.state.' + h.state)}</option>"
        for h in history
        if h.state != "REVOKED"
    )
    which = values.get("which", "version")
    return (
        f'<form method="post" action="/answers/{quote(answer_id)}/revoke" data-once '
        f'aria-labelledby="h-revoke"><input type="hidden" name="csrf" value="{e(ctx.session.csrf)}">'
        f'<h3 id="h-revoke">{t("revoke.title")}</h3><p class="meta">{t("revoke.intro")}</p>'
        f"<fieldset><legend>{t('revoke.which')}</legend>"
        f'<input type="radio" id="f-which-v" name="which" value="version"'
        f'{" checked" if which != "all" else ""}> <label class="inline" for="f-which-v">'
        f"{t('revoke.one_version')}</label> "
        f'<select id="f-version" name="version" aria-label="{t("revoke.one_version")}">{opts}</select><br>'
        f'<input type="radio" id="f-which-a" name="which" value="all"{" checked" if which == "all" else ""}> '
        f'<label class="inline" for="f-which-a">{t("revoke.all_versions")}</label>'
        f'<p class="hint">{t("revoke.all_hint")}</p>{_field_err(t, errors, "which")}{_field_err(t, errors, "version")}'
        "</fieldset>"
        + _text_input(t, errors, values, "reason", "revoke.reason", rows=3)
        + f'<label for="f-passphrase-revoke">{t("sign.passphrase")}</label>'
        '<input type="password" id="f-passphrase-revoke" name="passphrase" autocomplete="off" '
        'required maxlength="256" dir="ltr">'
        f'<p class="hint">{t("sign.passphrase_hint")}</p>{_field_err(t, errors, "passphrase")}'
        f'<p><button type="submit" class="danger">{t("revoke.submit")}</button></p></form>'
    )


def flash_block(t: Translator, done: str, version: str) -> str:
    if done not in ("approve", "reject", "research", "revoke"):
        return ""
    v = version if version.isdigit() and len(version) < 6 else "?"
    return (
        f'<div class="banner ok" role="status" id="flash"><strong>{t("flash." + done + ".title")}</strong>'
        f"<small>{t('flash.' + done + '.detail', v=v)}</small></div>"
    )


def package_page(
    ctx: Ctx,
    d: PackageDetail,
    *,
    errors: Sequence[FormError] = (),
    values: Mapping[str, str] | None = None,
    form_name: str = "approve",
    done: str = "",
    done_version: str = "",
) -> str:
    t, pkg = ctx.t, d.pkg
    values = values or {}
    banner = ""
    live = [a for a in d.answers if a.state == "LIVE"]
    if d.status is not PackageStatus.APPROVED:
        banner = draft_banner(t)
    if pkg.synthetic or any(a.entry.synthetic for a in d.answers):
        banner += f'<div class="banner demo"><strong>{t("banner.demo_item")}</strong></div>'
    drafts = (
        "".join(
            f'<article class="card"><p class="meta"><span class="chip draft">'
            f"{t('draft.origin.' + c.origin)}</span> {e(c.kind)}"
            + (f" · <bdi>{e(c.generator)}</bdi>" if c.generator else "")
            + f'</p><div class="drafttext" {_dir_attr(c.text)} data-origin="{e(c.origin)}">{e(c.text)}</div></article>'
            for c in pkg.draft_components
        )
        or f'<p class="meta">{t("draft.none")}</p>'
    )
    variants = "".join(f"<li {_dir_attr(v)}>{e(v)}</li>" for v in pkg.all_variants)
    must = "".join(f"<li>{e(m)}</li>" for m in d.must_define)
    history = (
        "".join(_answer_card(t, a, link=True) for a in d.answers)
        or f'<p class="meta">{t("history.none")}</p>'
    )
    decisions = "".join(_decision_row(t, x) for x in d.decisions)
    sources = (
        "".join(_source_card(t, i, s) for i, s in enumerate(pkg.sources))
        or f'<p class="meta">{t("source.none")}</p>'
    )

    actions = ""
    if ctx.session is None or ctx.session.role != "reviewer":
        actions = f'<div class="banner bad">{t("actions.not_reviewer")}</div>'
    elif not d.can_sign:
        actions = f'<div class="banner bad">{t("actions.not_authorised", topic=pkg.topic)}</div>'
    else:
        tabs = [("approve", "tab.approve")]
        if d.status is not PackageStatus.APPROVED:
            tabs += [("reject", "tab.reject"), ("research", "tab.research")]
        if live:
            tabs.append(("revoke", "tab.revoke"))
        buttons = "".join(
            f'<button type="button" role="tab" class="secondary" data-target="{k}" aria-selected="false" '
            f'aria-controls="panel-{k}" id="tab-{k}">{t(lbl)}</button>'
            for k, lbl in tabs
        )
        panels = []
        approve_vals = values if form_name == "approve" else {}
        panels.append(
            '<div class="card panel" data-panel="approve" id="panel-approve" role="tabpanel" aria-labelledby="tab-approve">'
            + (
                f'<div class="banner">{t("approve.corpus_missing")}</div>'
                if not d.corpus_available
                else ""
            )
            + _approve_form(ctx, d, errors if form_name == "approve" else (), approve_vals)
            + "</div>"
        )
        for name in ("reject", "research"):
            if d.status is not PackageStatus.APPROVED:
                panels.append(
                    f'<div class="card panel" data-panel="{name}" id="panel-{name}" role="tabpanel" aria-labelledby="tab-{name}">'
                    + _simple_form(
                        ctx,
                        pkg.package_id,
                        name,
                        errors if form_name == name else (),
                        values if form_name == name else {},
                        danger=name == "reject",
                    )
                    + "</div>"
                )
        if live:
            aid = live[-1].entry.answer_id
            hist = [a for a in d.answers if a.entry.answer_id == aid]
            panels.append(
                '<div class="card panel" data-panel="revoke" id="panel-revoke" role="tabpanel" aria-labelledby="tab-revoke">'
                + _revoke_form(
                    ctx,
                    aid,
                    hist,
                    errors if form_name == "revoke" else (),
                    values if form_name == "revoke" else {},
                )
                + "</div>"
            )
        actions = (
            f'<div class="tabs" role="tablist" data-tabs data-initial="{e(form_name)}" '
            f'aria-label="{t("actions.title")}">{buttons}</div>{"".join(panels)}'
        )
    body = (
        f"<h1><bdi>{e(pkg.package_id)}</bdi></h1>"
        f'<p>{status_chip(t, d.status)}<span class="chip">{t("list.topic")}: <bdi>{e(pkg.topic)}</bdi></span>'
        f'<span class="chip">{t("list.language")}: <bdi>{e(pkg.language)}</bdi></span></p>'
        f"{banner}{flash_block(t, done, done_version)}{_errors_block(t, errors)}"
        + (
            f'<div class="banner bad" role="alert">{t("detail.disagreement")}</div>'
            if d.disagreement
            else ""
        )
        + f'<section aria-labelledby="h-q"><h2 id="h-q">{t("detail.question")}</h2>'
        f'<div class="card"><p {_dir_attr(pkg.question)} lang="{e(pkg.language)}"><strong>{e(pkg.question)}</strong></p>'
        f"<h3>{t('detail.variants')}</h3><ul>{variants}</ul>"
        + (f"<h3>{t('detail.must_define')}</h3><ul>{must}</ul>" if must else "")
        + "</div></section>"
        f'<section aria-labelledby="h-draft"><h2 id="h-draft">{t("detail.draft")}</h2>'
        f'<div class="banner"><strong>{t("draft.warning")}</strong></div>{drafts}</section>'
        f'<section aria-labelledby="h-src"><h2 id="h-src">{t("detail.sources")}</h2>'
        f'<p class="meta">{t("source.explain")}</p>{sources}</section>'
        f"{_scope_view(t, pkg)}"
        f'<section aria-labelledby="h-hist"><h2 id="h-hist">{t("detail.history")}</h2>'
        f"{history}"
        + (f"<h3>{t('detail.decisions')}</h3><ul>{decisions}</ul>" if decisions else "")
        + "</section>"
        f'<section aria-labelledby="h-act"><h2 id="h-act">{t("actions.title")}</h2>{actions}</section>'
    )
    return layout(ctx, pkg.package_id, body)


# ---- answers ------------------------------------------------------------------------------


def answers_page(ctx: Ctx, groups: Sequence[Sequence[AnswerView]]) -> str:
    t = ctx.t
    if not groups:
        body = f'<h1>{t("answers.title")}</h1><p class="card">{t("answers.empty")}</p>'
        return layout(ctx, t.raw("answers.title"), body)
    cards = "".join(_answer_card(t, g[-1], link=True) for g in groups)
    return layout(ctx, t.raw("answers.title"), f"<h1>{t('answers.title')}</h1>{cards}")


def answer_page(
    ctx: Ctx,
    history: Sequence[AnswerView],
    *,
    can_sign: bool,
    errors: Sequence[FormError] = (),
    values: Mapping[str, str] | None = None,
    done: str = "",
) -> str:
    t = ctx.t
    aid = history[-1].entry.answer_id
    cards = "".join(_answer_card(t, a) for a in history)
    pkg_id = history[-1].package_id
    back = (
        f'<p><a href="/packages/{quote(pkg_id)}">{t("answers.back_pkg")}</a></p>' if pkg_id else ""
    )
    form = ""
    if can_sign and any(h.state != "REVOKED" for h in history):
        form = (
            f'<section aria-labelledby="h-revoke"><div class="card">'
            f"{_revoke_form(ctx, aid, history, errors, values or {})}</div></section>"
        )
    body = (
        f"<h1><bdi>{e(aid)}</bdi></h1>{back}{flash_block(t, done, '')}{_errors_block(t, errors)}"
        f"<h2>{t('detail.history')}</h2>{cards}{form}"
    )
    return layout(ctx, aid, body)


def error_page(ctx: Ctx, status: int, key: str) -> str:
    t = ctx.t
    body = (
        f'<div class="card"><h1>{status}</h1><p role="alert">{t(key)}</p>'
        f'<p><a href="/">{t("error.home")}</a></p></div>'
    )
    return layout(ctx, str(status), body, show_nav=ctx.session is not None)
