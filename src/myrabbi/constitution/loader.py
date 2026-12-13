"""Load the constitution and verify it against its pinned hash (fail closed).

Threat model, stated honestly: the pin detects *accidental or runtime* modification
of the packaged file and forces constitutional edits to be explicit source-control
changes (the pin file must change in the same commit and is visible in review). It does
not stop a malicious committer; branch protection and human review do (SECURITY.md).
"""

from __future__ import annotations

import hashlib
import importlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from myrabbi.errors import ConstitutionalOverrideError, ConstitutionIntegrityError

_PKG_DIR = Path(__file__).parent
DEFAULT_PATH = _PKG_DIR / "constitution.v1.json"
DEFAULT_PIN_PATH = _PKG_DIR / "constitution.v1.sha256"


class Article(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    text: str
    enforcer: str
    status: Literal["implemented", "partial", "planned"]
    note: str | None = None


class Constitution(BaseModel):
    model_config = ConfigDict(frozen=True)

    version: str
    status: str
    preamble: str
    articles: tuple[Article, ...]
    sha256: str = ""

    def article(self, article_id: str) -> Article:
        for art in self.articles:
            if art.id == article_id:
                return art
        raise ConstitutionIntegrityError(f"unknown constitutional article {article_id!r}")

    def amend(self, *_: object, **__: object) -> None:
        """There is deliberately no runtime amendment path."""
        raise ConstitutionalOverrideError(
            "the constitution cannot be amended at runtime; change the reviewed source file"
        )

    def resolve_enforcer(self, article_id: str) -> object:
        """Import the enforcer an article names; raises if it does not exist."""
        target = self.article(article_id).enforcer
        parts = target.split(".")
        for split in range(len(parts), 0, -1):
            try:
                obj: object = importlib.import_module(".".join(parts[:split]))
            except ImportError:
                continue
            for attr in parts[split:]:
                obj = getattr(obj, attr)
            return obj
        raise ConstitutionIntegrityError(f"enforcer {target!r} is not importable")


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_constitution(path: Path = DEFAULT_PATH, pin_path: Path = DEFAULT_PIN_PATH) -> Constitution:
    try:
        actual = file_sha256(path)
        pinned = pin_path.read_text(encoding="utf-8").strip().lower()
    except OSError as exc:
        raise ConstitutionIntegrityError(f"constitution or pin unreadable: {exc}") from exc
    if actual != pinned:
        raise ConstitutionIntegrityError("constitution does not match its pinned sha256")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        const = Constitution.model_validate({**data, "sha256": actual})
    except (ValueError, ValidationError) as exc:
        raise ConstitutionIntegrityError(f"constitution malformed: {exc}") from exc
    ids = [a.id for a in const.articles]
    if len(ids) != len(set(ids)) or not ids:
        raise ConstitutionIntegrityError("constitution article ids must be unique and non-empty")
    return const
