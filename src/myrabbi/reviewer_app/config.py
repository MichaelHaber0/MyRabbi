"""Static configuration of the reviewer application."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DEFAULT_IDLE_TIMEOUT_S = 30 * 60
DEFAULT_ABSOLUTE_TIMEOUT_S = 8 * 60 * 60
DEFAULT_MAX_FAILED_LOGINS = 5
DEFAULT_LOCKOUT_S = 15 * 60
DEFAULT_MAX_BODY_BYTES = 128 * 1024


@dataclass(frozen=True, slots=True)
class AppConfig:
    """``production=True`` (the default for a real run) refuses synthetic/demo reviewers and
    synthetic answers; ``--demo`` is the only way to run with them."""

    workspace: Path
    directory_path: Path
    packages_dir: Path
    corpus_path: Path | None = None
    corpus_version: str = "unversioned-local"
    authority_policy_version: str | None = None
    production: bool = True
    demo: bool = False
    demo_passphrase: str | None = None  # shown on the login page ONLY in demo mode (synthetic)
    default_lang: str = "en"
    idle_timeout_s: int = DEFAULT_IDLE_TIMEOUT_S
    absolute_timeout_s: int = DEFAULT_ABSOLUTE_TIMEOUT_S
    max_failed_logins: int = DEFAULT_MAX_FAILED_LOGINS
    lockout_s: int = DEFAULT_LOCKOUT_S
    max_body_bytes: int = DEFAULT_MAX_BODY_BYTES

    def __post_init__(self) -> None:
        if self.demo and self.production:
            raise ValueError("demo mode (synthetic reviewer) can never run in production mode")
        if self.demo_passphrase is not None and not self.demo:
            raise ValueError("a demo passphrase may only be configured in demo mode")
        if self.default_lang not in ("en", "he"):
            raise ValueError("default_lang must be 'en' or 'he'")
        if self.idle_timeout_s < 1 or self.max_failed_logins < 1 or self.max_body_bytes < 1024:
            raise ValueError("invalid security limits")

    @property
    def keys_dir(self) -> Path:
        return self.workspace / "keys"

    @property
    def library_path(self) -> Path:
        return self.workspace / "library.jsonl"

    @property
    def decisions_path(self) -> Path:
        return self.workspace / "decisions.jsonl"

    @property
    def audit_path(self) -> Path:
        return self.workspace / "audit.jsonl"
