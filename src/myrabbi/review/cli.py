"""Local reviewer command line. Run on the REVIEWER'S machine; never deployed with the bot.

    reviewer keygen --id human/<name> --out key.pem
    reviewer queue | show <id> | source <ref> | template <id> > answer.json
    reviewer approve <id> --answer answer.json --key key.pem
    reviewer reject|research <id> --reason "..." --key key.pem --id human/<name>
    reviewer revoke <answer_id> --reason "..." --key key.pem --id human/<name>
    reviewer dissent|resolve ...

A reviewer's private key is encrypted with a passphrase they choose and is read here only to sign.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import json
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import TextIO

from myrabbi.authority.scope import ScopeSpec
from myrabbi.library.collections import CORE_POLICY
from myrabbi.library.store import LibraryStore
from myrabbi.pipeline.processor import question_fingerprint
from myrabbi.retrieval.engine import Retriever
from myrabbi.review.workspace import ReviewWorkspace, ReviewWorkspaceError, load_directory
from myrabbi.reviewed import ReviewedAnswerLibrary, ReviewerKey

DEFAULT_HOME = Path.home() / ".myrabbi-review"

ANSWER_TEMPLATE: dict[str, object] = {
    "answer_id": "",
    "version": 1,
    "answer_text": "WRITE THE ANSWER IN YOUR OWN WORDS (sent to users verbatim)",
    "question_variants": ["list every exact phrasing you approve; matching is exact, not semantic"],
    "scope": {
        "topic": "",
        "communities": [],
        "traditions": [],
        "primary_authorities": [],
        "topic_authorities": [],
        "required_customs": [],
        "excluded_customs": [],
        "required_circumstances": [],
        "excluded_circumstances": [],
        "exceptions": [],
        "authority_policy_version": "",
    },
    "evidence": [{"ref": "", "version_title": "", "quote": "exact words from the source"}],
    "conflicts_with": [],
    "review_date": "",
}


def _ws(args: argparse.Namespace) -> tuple[ReviewWorkspace, LibraryStore]:
    home: Path = args.home
    directory = load_directory(home / "reviewers.json", production=not args.allow_synthetic)
    store = LibraryStore(args.corpus, policy=CORE_POLICY)
    try:
        lib = ReviewedAnswerLibrary(
            directory, production=not args.allow_synthetic, store_path=home / "library.jsonl"
        )
        ws = ReviewWorkspace(
            directory=directory,
            library=lib,
            retriever=Retriever(store),
            decisions_path=home / "decisions.jsonl",
            corpus_version=args.corpus_version,
        )
    except BaseException:
        store.close()  # fail closed without leaking the connection
        raise
    return ws, store


def _key(args: argparse.Namespace, ask: Callable[[str], str]) -> ReviewerKey:
    return ReviewerKey.load(Path(args.key), ask("Key passphrase: ").encode())


def main(
    argv: list[str],
    *,
    out: TextIO = sys.stdout,
    ask: Callable[[str], str] = getpass.getpass,
) -> int:
    p = argparse.ArgumentParser(prog="reviewer", description=__doc__)
    p.add_argument("--home", type=Path, default=DEFAULT_HOME)
    p.add_argument("--corpus", default="var/corpus/library.db")
    p.add_argument("--candidates", type=Path, default=Path("data/review/candidates"))
    p.add_argument("--corpus-version", default="unversioned-local")
    p.add_argument("--allow-synthetic", action="store_true", help="tests/demos only")
    sub = p.add_subparsers(dest="cmd", required=True)
    kg = sub.add_parser("keygen")
    kg.add_argument("--id", required=True)
    kg.add_argument("--out", type=Path, required=True)
    kg.add_argument("--topics", default="*")
    sub.add_parser("queue")
    for name in ("show", "template"):
        sub.add_parser(name).add_argument("candidate")
    sub.add_parser("source").add_argument("ref")
    ap = sub.add_parser("approve")
    ap.add_argument("candidate")
    ap.add_argument("--answer", type=Path, required=True)
    ap.add_argument("--key", required=True)
    for name in ("reject", "research"):
        q = sub.add_parser(name)
        q.add_argument("candidate")
        q.add_argument("--reason", required=True)
        q.add_argument("--key", required=True)
        q.add_argument("--id", required=True)
    rv = sub.add_parser("revoke")
    rv.add_argument("answer_id")
    rv.add_argument("--version", type=int)
    rv.add_argument("--reason", required=True)
    rv.add_argument("--key", required=True)
    rv.add_argument("--id", required=True)
    ds = sub.add_parser("dissent")
    ds.add_argument("answer_id")
    ds.add_argument("--version", type=int, required=True)
    ds.add_argument("--note", required=True)
    ds.add_argument("--dissent-id", required=True)
    ds.add_argument("--key", required=True)
    ds.add_argument("--id", required=True)
    rs = sub.add_parser("resolve")
    rs.add_argument("dissent_id")
    rs.add_argument("--outcome", required=True)
    rs.add_argument("--key", required=True)
    rs.add_argument("--id", required=True)
    args = p.parse_args(argv)

    def w(s: str = "") -> None:
        print(s, file=out)

    try:
        if args.cmd == "keygen":
            pw = ask("Choose a key passphrase (min 12 chars): ")
            if pw != ask("Repeat passphrase: "):
                w("passphrases differ")
                return 2
            k = ReviewerKey.generate()
            k.save(args.out, pw.encode())
            w(f"Private key written (encrypted) to {args.out}. KEEP IT PRIVATE; never email it.")
            w("Give the operator ONLY this enrolment entry:")
            w(
                json.dumps(
                    {
                        "id": args.id,
                        "public_key_b64": base64.b64encode(k.public_bytes()).decode(),
                        "topics": args.topics.split(","),
                        "synthetic": False,
                        "can_revoke": True,
                    },
                    indent=2,
                )
            )
            return 0
        ws, store = _ws(args)
        try:
            cands = ws.load_candidates(args.candidates)
            by_id = {c.candidate_id: c for c in cands}
            if args.cmd == "queue":
                for c in ws.queue(cands):
                    w(f"{c.candidate_id}\t[{c.topic}]\t{c.canonical_question}")
            elif args.cmd == "show":
                c = by_id[args.candidate]
                w(f"{c.candidate_id} [{c.topic}] {c.canonical_question}")
                w("Status: UNAPPROVED candidate. No answer is proposed; you write it.")
                for e in c.retrieved_evidence:
                    w(
                        f"- {e.ref} | {e.version_title} | {e.language} | "
                        f"licence label (unverified): {e.license_label}"
                    )
                for d in ws.decisions_for(c.candidate_id):
                    w(f"decision {d.decision_id}: {d.kind.value} by {d.reviewer_id} ({d.reason})")
                if ws.disagreements(c.candidate_id):
                    w("!! reviewers DISAGREE on this candidate - needs resolution")
            elif args.cmd == "template":
                c = by_id[args.candidate]
                tpl = json.loads(json.dumps(ANSWER_TEMPLATE))
                tpl["answer_id"] = c.candidate_id
                tpl["question_variants"] = [c.canonical_question]
                tpl["scope"]["topic"] = c.topic
                w(json.dumps(tpl, indent=2, ensure_ascii=False))
            elif args.cmd == "source":
                for h in ws.read_source(args.ref):
                    w(f"[{h.version_title} | {h.language} | {h.license}]\n{h.text}\n")
                cmp = ws.compare_editions(args.ref)
                w(f"editions identical after normalisation: {cmp.identical_text}")
            elif args.cmd == "approve":
                spec = json.loads(args.answer.read_text(encoding="utf-8"))
                key = _key(args, ask)
                scope = ScopeSpec.model_validate(
                    {
                        **spec["scope"],
                        **{
                            k: frozenset(spec["scope"].get(k, []))
                            for k in (
                                "communities",
                                "traditions",
                                "primary_authorities",
                                "topic_authorities",
                                "required_customs",
                                "excluded_customs",
                            )
                        },
                    }
                )
                ans = ws.build_answer(
                    answer_id=spec["answer_id"],
                    version=int(spec["version"]),
                    canonical_question=spec["question_variants"][0],
                    variants=frozenset(question_fingerprint(v) for v in spec["question_variants"]),
                    text=spec["answer_text"],
                    scope=scope,
                    evidence=[(e["ref"], e["version_title"], e["quote"]) for e in spec["evidence"]],
                    reviewer_id=spec["reviewer_id"],
                    review_date=spec.get("review_date") or date.today().isoformat(),
                    supersedes=spec.get("supersedes"),
                    conflicts_with=frozenset(spec.get("conflicts_with", [])),
                    synthetic=bool(spec.get("synthetic", False)),
                )
                ws.approve(args.candidate, ans, key)
                w(
                    f"Signed and recorded {ans.answer_id} v{ans.version}. "
                    f"Review date {ans.review_date}."
                )
            elif args.cmd in ("reject", "research"):
                key = _key(args, ask)
                at = date.today().isoformat()
                if args.cmd == "reject":
                    ws.reject(args.candidate, args.id, key, args.reason, at)
                else:
                    ws.request_research(args.candidate, args.id, key, args.reason, at)
                w("Recorded (signed).")
            elif args.cmd == "revoke":
                ws.revoke(
                    args.answer_id,
                    args.version,
                    args.id,
                    _key(args, ask),
                    args.reason,
                    date.today().isoformat(),
                )
                w("Revoked (signed). Users will no longer receive it.")
            elif args.cmd == "dissent":
                ws.dissent(
                    args.dissent_id,
                    args.answer_id,
                    args.version,
                    args.id,
                    _key(args, ask),
                    args.note,
                    date.today().isoformat(),
                )
                w("Dissent recorded (signed). The answer is suspended until resolved.")
            elif args.cmd == "resolve":
                ws.resolve_dissent(
                    args.dissent_id,
                    args.id,
                    _key(args, ask),
                    args.outcome,
                    date.today().isoformat(),
                )
                w("Resolution recorded (signed).")
        finally:
            store.close()
        return 0
    except (ReviewWorkspaceError, KeyError, ValueError) as exc:
        w(f"REFUSED: {type(exc).__name__}: {exc}")
        return 1
    except Exception as exc:  # fail closed, no traceback with possible content
        w(f"REFUSED: {type(exc).__name__}")
        return 1
