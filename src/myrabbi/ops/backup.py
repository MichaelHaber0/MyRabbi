"""Consistent backup and verified restore of MyRabbi's runtime data directory.

* SQLite files are copied with the SQLite online-backup API (consistent even while in use).
* Every file's sha256 goes into a manifest inside the archive; restore recomputes and refuses any
  mismatch, any unsafe archive member (absolute path, ``..``, links, devices) and any restore
  into a non-empty directory unless ``force`` is given.
* SECRETS ARE NEVER BACKED UP BY THIS TOOL: files that look like keys (``*.pem``, ``*.key``,
  ``.env``, ``*secret*``) are skipped and reported. Keep the master key, Fernet key and reviewer
  private keys in their own secured store (see docs/SECURITY_OPERATIONS.md). Profile contents in
  the backup are Fernet-encrypted at rest and useless without that key.
* After restoring, a hash-chained audit log (``audit.jsonl``), if present, is re-verified.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from myrabbi.errors import FailClosedError

MANIFEST = "MANIFEST.json"
_SECRET_NAMES = (".env",)
_SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx")


class BackupError(FailClosedError):
    """Backup or restore refused."""


def _is_secret(p: Path) -> bool:
    n = p.name.lower()
    return n in _SECRET_NAMES or n.endswith(_SECRET_SUFFIXES) or "secret" in n


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_sqlite(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return fh.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def create_backup(src: Path, dest: Path) -> dict[str, Any]:
    if not src.is_dir():
        raise BackupError(f"not a directory: {src}")
    if dest.exists():
        raise BackupError("destination exists; refusing to overwrite a backup")
    files: dict[str, str] = {}
    skipped: list[str] = []
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        staged: list[tuple[str, Path]] = []
        for p in sorted(src.rglob("*")):
            if not p.is_file() or p.is_symlink():
                continue
            rel = p.relative_to(src).as_posix()
            if _is_secret(p):
                skipped.append(rel)
                continue
            if p.name.endswith(("-wal", "-shm")):
                continue  # folded into the main file by the online backup below
            out = tmp / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            if _is_sqlite(p):
                con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
                try:
                    dst = sqlite3.connect(out)
                    try:
                        con.backup(dst)
                    finally:
                        dst.close()
                finally:
                    con.close()
            else:
                out.write_bytes(p.read_bytes())
            files[rel] = _sha(out)
            staged.append((rel, out))
        manifest = {
            "format": "myrabbi-backup-v1",
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "files": files,
            "skipped_secret_like_files": skipped,
        }
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(dest, "w:gz") as tar:
            blob = json.dumps(manifest, indent=2, sort_keys=True).encode()
            ti = tarfile.TarInfo(MANIFEST)
            ti.size = len(blob)
            tar.addfile(ti, io.BytesIO(blob))
            for rel, out in staged:
                tar.add(out, arcname=rel, recursive=False)
    dest.chmod(0o600)
    return dict(manifest)


def _safe_member(m: tarfile.TarInfo) -> None:
    pp = PurePosixPath(m.name)
    if pp.is_absolute() or ".." in pp.parts or not (m.isfile()):
        raise BackupError(f"unsafe archive member refused: {m.name!r}")


def restore_backup(archive: Path, target: Path, *, force: bool = False) -> dict[str, Any]:
    if target.exists() and any(target.iterdir()) and not force:
        raise BackupError("target directory is not empty (use force to restore over it)")
    try:
        with tarfile.open(archive, "r:gz") as tar:
            members = tar.getmembers()
            for m in members:
                _safe_member(m)
            by_name = {m.name: m for m in members}
            if MANIFEST not in by_name:
                raise BackupError("archive has no manifest")
            mf = tar.extractfile(by_name[MANIFEST])
            if mf is None:
                raise BackupError("manifest unreadable")
            manifest = json.loads(mf.read())
            if manifest.get("format") != "myrabbi-backup-v1":
                raise BackupError("unknown backup format")
            listed: dict[str, str] = manifest["files"]
            if set(listed) != set(by_name) - {MANIFEST}:
                raise BackupError("archive contents do not match the manifest")
            with tempfile.TemporaryDirectory() as tmp_s:
                tmp = Path(tmp_s)
                for rel, want in listed.items():
                    data = tar.extractfile(by_name[rel])
                    if data is None:
                        raise BackupError(f"unreadable member {rel}")
                    out = tmp / rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(data.read())
                    if _sha(out) != want:
                        raise BackupError(f"checksum mismatch: {rel}")
                audit = tmp / "audit.jsonl"
                if audit.exists():
                    from myrabbi.audit import AuditLog

                    AuditLog(audit).verify()  # raises AuditIntegrityError if the chain is broken
                target.mkdir(parents=True, exist_ok=True)
                for rel in listed:
                    dst = target / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(tmp / rel, dst) if tmp.stat().st_dev == target.stat().st_dev else (
                        dst.write_bytes((tmp / rel).read_bytes())
                    )
    except (tarfile.TarError, OSError, ValueError, KeyError) as exc:
        raise BackupError(f"restore failed: {type(exc).__name__}") from exc
    return dict(manifest)
