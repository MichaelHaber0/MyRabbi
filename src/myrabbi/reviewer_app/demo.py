"""A fully SYNTHETIC demo workspace: fake corpus, fake reviewers (flagged ``synthetic``), fake
packages labelled DEMO. It exists to show and test the interface. Nothing in it is religious
content, no real reviewer is involved, and synthetic reviewers are refused in production mode.
"""

from __future__ import annotations

import base64
import json
import shutil
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path

from myrabbi.library.collections import CORE_POLICY
from myrabbi.library.models import (
    Collection,
    EditionRecord,
    ProvenanceStep,
    WorkRecord,
    edition_id_for,
)
from myrabbi.library.store import LibraryStore
from myrabbi.retrieval.index import build_index
from myrabbi.reviewer_app.config import AppConfig
from myrabbi.reviewer_app.keyfile import generate_v2
from myrabbi.reviewer_app.models import ReviewPackage, load_packages
from myrabbi.reviewer_app.service import ReviewerService, reviewer_slug
from myrabbi.sources.license import classify_license

DEMO_REVIEWER = "human/DEMO-reviewer-1"
DEMO_REVIEWER_2 = "human/DEMO-reviewer-2"  # authorised only for "demo-topic-2"
DEMO_PASSPHRASE = "demo-only-synthetic-passphrase"  # noqa: S105 - synthetic, shown on purpose
DEMO_POLICY = "authority-policy-demo-1"
DEMO_CORPUS_VERSION = "demo-corpus-1"
DEMO_SCRYPT_N = 2**15
WORK = "Synthetic Demo Law"


def _edition(version_title: str, language: str) -> EditionRecord:
    return EditionRecord(
        edition_id=edition_id_for("synthetic", WORK, version_title, language),
        work_id=WORK,
        collection=Collection.CORE,
        provider="synthetic",
        version_title=version_title,
        language=language,
        source_url="https://example.invalid/synthetic",
        license_raw="Public Domain",
        license_class=classify_license("Public Domain").value,
        upstream_object="synthetic",
        upstream_generation="1",
        upstream_md5="0",
        content_sha256="0" * 64,
        segment_count=0,
        imported_at=datetime(2026, 1, 1, tzinfo=UTC),
        provenance=(ProvenanceStep(step="synthetic", detail={}),),
    )


def build_corpus(path: Path, packages: list[ReviewPackage]) -> None:
    """A synthetic library holding exactly the passages quoted by the demo packages."""
    by_edition: dict[tuple[str, str], list[tuple[str, str, str]]] = {}
    for p in packages:
        for s in p.sources:
            segs = by_edition.setdefault((s.version_title, s.language), [])
            if all(ref != s.ref for ref, _, _ in segs):  # one segment per ref per edition
                segs.append((s.ref, WORK, s.text))
    store = LibraryStore(path, policy=CORE_POLICY)
    try:
        store.add_work(WorkRecord(work_id=WORK, en_title=WORK))
        for (title, lang), segs in sorted(by_edition.items()):
            store.add_edition(_edition(title, lang), segs)
        build_index(store)
    finally:
        store.close()


def _enrol(
    workspace: Path, reviewer_id: str, topics: list[str], *, scrypt_n: int
) -> dict[str, object]:
    pub = generate_v2(
        workspace / "keys" / f"{reviewer_slug(reviewer_id)}.key.json",
        DEMO_PASSPHRASE.encode(),
        n=scrypt_n,
    )
    return {
        "id": reviewer_id,
        "public_key_b64": base64.b64encode(pub).decode(),
        "topics": topics,
        "synthetic": True,
        "can_revoke": True,
    }


def build_demo_workspace(
    workspace: Path, *, port: int = 8765, scrypt_n: int = DEMO_SCRYPT_N, populate: bool = True
) -> AppConfig:
    """Create (once) and return the config of a demo workspace. An existing demo workspace is
    reused as is; a non-empty workspace that is not a demo one is refused."""
    marker = workspace / ".demo"
    workspace.mkdir(parents=True, exist_ok=True)
    if not marker.exists():
        if any(workspace.iterdir()):
            raise ValueError("refusing to create a demo inside a non-empty, non-demo workspace")
        (workspace / "keys").mkdir()
        (workspace / "packages").mkdir()
        src = resources.files("myrabbi.reviewer_app") / "demo_data"
        for f in sorted(src.iterdir(), key=lambda x: x.name):
            if f.name.endswith(".json"):
                with resources.as_file(f) as real:
                    shutil.copyfile(real, workspace / "packages" / f.name)
        pkgs, problems = load_packages(workspace / "packages", None)
        if problems:
            raise ValueError("demo packages invalid")
        build_corpus(workspace / "corpus.db", pkgs)
        reviewers = [
            _enrol(workspace, DEMO_REVIEWER, ["*"], scrypt_n=scrypt_n),
            _enrol(workspace, DEMO_REVIEWER_2, ["demo-topic-2"], scrypt_n=scrypt_n),
        ]
        (workspace / "reviewers.json").write_text(
            json.dumps({"reviewers": reviewers}, indent=2), encoding="utf-8"
        )
        marker.write_text("synthetic demo workspace; contains no real data\n", encoding="utf-8")
        cfg = demo_config(workspace)
        if populate:
            _populate(cfg)
    return demo_config(workspace)


def demo_config(workspace: Path, **overrides: object) -> AppConfig:
    base: dict[str, object] = {
        "workspace": workspace,
        "directory_path": workspace / "reviewers.json",
        "packages_dir": workspace / "packages",
        "corpus_path": workspace / "corpus.db",
        "corpus_version": DEMO_CORPUS_VERSION,
        "authority_policy_version": DEMO_POLICY,
        "production": False,
        "demo": True,
        "demo_passphrase": DEMO_PASSPHRASE,
    }
    base.update(overrides)
    return AppConfig(**base)  # type: ignore[arg-type]


def _populate(cfg: AppConfig) -> None:
    """Record a few DEMO decisions through the REAL service path (login, signature, library)."""
    svc = ReviewerService(cfg)
    try:
        res = svc.login(DEMO_REVIEWER, DEMO_PASSPHRASE)
        assert res.session is not None  # noqa: S101 - demo bootstrap
        s = res.session
        pkg = next(p for p in svc.load_packages() if p.package_id == "demo-already-approved")
        src = pkg.sources[0]

        def form(text: str, version: int) -> dict[str, str]:
            return {
                "answer_text": text,
                "variants": pkg.question,
                "communities": "synthetic-community-a",
                "primary_authorities": "synthetic-posek-a",
                "use_0": "on",
                "quote_0": src.text,
                "own_words": "on",
                "expected_version": str(version),
                "passphrase": DEMO_PASSPHRASE,
            }

        r1 = svc.approve(
            s, pkg.package_id, form("DEMO wording (version 1): store it only if dry.", 1)
        )
        r2 = svc.approve(
            s,
            pkg.package_id,
            form(
                "DEMO wording (version 2): a dry cellar is required; otherwise do not store it.", 2
            ),
        )
        r3 = svc.request_research(
            s,
            "demo-needs-research",
            {"reason": "DEMO: needs a second source.", "passphrase": DEMO_PASSPHRASE},
        )
        if not (r1.ok and r2.ok and r3.ok):
            raise ValueError("demo population failed")
    finally:
        svc.close()
