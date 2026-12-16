"""Command line of ``scripts/reviewer_app.py``."""

from __future__ import annotations

import argparse
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

from myrabbi.errors import FailClosedError
from myrabbi.reviewer_app.config import (
    DEFAULT_IDLE_TIMEOUT_S,
    DEFAULT_MAX_FAILED_LOGINS,
    AppConfig,
)
from myrabbi.reviewer_app.security import NonLoopbackError, require_loopback

DEFAULT_WORKSPACE = Path("var/reviewer_app")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="reviewer_app", description=__doc__)
    p.add_argument("--host", default="127.0.0.1", help="loopback address only (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--workspace", type=Path, default=None, help="folder for keys, packages, logs")
    p.add_argument("--directory", type=Path, default=None, help="reviewers.json (public keys)")
    p.add_argument("--packages", type=Path, default=None, help="folder of package JSON files")
    p.add_argument("--corpus", type=Path, default=None, help="local library database (library.db)")
    p.add_argument("--corpus-version", default="unversioned-local")
    p.add_argument("--authority-policy-version", default=None)
    p.add_argument("--idle-timeout", type=int, default=DEFAULT_IDLE_TIMEOUT_S, help="seconds")
    p.add_argument("--max-failed-logins", type=int, default=DEFAULT_MAX_FAILED_LOGINS)
    p.add_argument("--lang", choices=("en", "he"), default="en")
    p.add_argument(
        "--demo",
        action="store_true",
        help="run with a SYNTHETIC demo reviewer and DEMO packages (never production)",
    )
    return p


def make_config(args: argparse.Namespace) -> AppConfig:
    if args.demo:
        from myrabbi.reviewer_app.demo import build_demo_workspace, demo_config

        ws = args.workspace or Path(tempfile.mkdtemp(prefix="myrabbi-reviewer-demo-"))
        build_demo_workspace(ws, port=args.port)
        return demo_config(
            ws,
            idle_timeout_s=args.idle_timeout,
            max_failed_logins=args.max_failed_logins,
            default_lang=args.lang,
        )
    ws = args.workspace or DEFAULT_WORKSPACE
    return AppConfig(
        workspace=ws,
        directory_path=args.directory or ws / "reviewers.json",
        packages_dir=args.packages or ws / "packages",
        corpus_path=args.corpus,
        corpus_version=args.corpus_version,
        authority_policy_version=args.authority_policy_version,
        production=True,  # always: synthetic/demo reviewers are refused outside --demo
        idle_timeout_s=args.idle_timeout,
        max_failed_logins=args.max_failed_logins,
        default_lang=args.lang,
    )


def main(
    argv: list[str],
    *,
    out: TextIO = sys.stdout,
    run: Callable[..., None] | None = None,
) -> int:
    args = build_parser().parse_args(argv)

    def w(s: str = "") -> None:
        print(s, file=out)

    try:
        require_loopback(args.host)  # refuse BEFORE touching the workspace or the network
        cfg = make_config(args)
        from myrabbi.reviewer_app.demo import DEMO_PASSPHRASE, DEMO_REVIEWER
        from myrabbi.reviewer_app.server import ServerHandle

        handle = ServerHandle(cfg, host=args.host, port=args.port)
    except NonLoopbackError as exc:
        w(f"REFUSED: {exc}")
        return 2
    except (FailClosedError, ValueError, OSError) as exc:
        w(f"REFUSED: {type(exc).__name__}: {exc}")
        return 1
    w(f"MyRabbi reviewer app listening on {handle.url} (loopback only)")
    w(f"workspace: {cfg.workspace}")
    if cfg.demo:
        w("DEMO MODE: synthetic reviewer and DEMO packages; nothing here is real.")
        w(f"  reviewer id : {DEMO_REVIEWER}")
        w(f"  passphrase  : {DEMO_PASSPHRASE}")
    w("Press Ctrl+C to stop.")
    try:
        (run or (lambda h: h.serve_forever()))(handle)
    except KeyboardInterrupt:
        w("stopping")
    finally:
        handle.stop()
    return 0
