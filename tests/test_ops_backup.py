"""Backup/restore: consistency, secrets excluded, tamper and path-traversal refusal."""

from __future__ import annotations

import io
import json
import sqlite3
import tarfile
from pathlib import Path

import pytest

from myrabbi.audit import AuditEvent, AuditLog
from myrabbi.errors import AuditIntegrityError
from myrabbi.ops import BackupError, create_backup, restore_backup


def _data(tmp: Path) -> Path:
    d = tmp / "data"
    d.mkdir()
    db = sqlite3.connect(d / "profiles.db")
    db.execute("CREATE TABLE t(x TEXT)")
    db.execute("INSERT INTO t VALUES ('encrypted-blob')")
    db.commit()
    db.close()
    (d / "consent.jsonl").write_text('{"purpose":"profile"}\n')
    (d / "reviewer.pem").write_text("-----BEGIN ENCRYPTED PRIVATE KEY-----")
    (d / ".env").write_text("SECRET=1")
    log = AuditLog(d / "audit.jsonl")
    for i in range(3):
        log.append(AuditEvent(kind="k", outcome="ok", detail={"i": i}))
    return d


def test_roundtrip_restores_verified_files_and_never_includes_secrets(tmp_path: Path) -> None:
    d = _data(tmp_path)
    m = create_backup(d, tmp_path / "b.tar.gz")
    assert set(m["files"]) == {"profiles.db", "consent.jsonl", "audit.jsonl"}
    assert set(m["skipped_secret_like_files"]) == {"reviewer.pem", ".env"}
    out = tmp_path / "restored"
    restore_backup(tmp_path / "b.tar.gz", out)
    db = sqlite3.connect(out / "profiles.db")
    try:
        assert db.execute("SELECT x FROM t").fetchone() == ("encrypted-blob",)
    finally:
        db.close()
    assert AuditLog(out / "audit.jsonl").verify() == 3
    assert not (out / "reviewer.pem").exists() and not (out / ".env").exists()


def test_backup_is_consistent_while_the_database_is_open_for_writing(tmp_path: Path) -> None:
    d = _data(tmp_path)
    live = sqlite3.connect(d / "profiles.db")
    live.execute("INSERT INTO t VALUES ('uncommitted')")  # open transaction must not corrupt
    create_backup(d, tmp_path / "b.tar.gz")
    live.rollback()
    live.close()
    restore_backup(tmp_path / "b.tar.gz", tmp_path / "r")
    db = sqlite3.connect(tmp_path / "r" / "profiles.db")
    try:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    finally:
        db.close()


def test_refuses_to_overwrite_a_backup_or_a_nonempty_target(tmp_path: Path) -> None:
    d = _data(tmp_path)
    create_backup(d, tmp_path / "b.tar.gz")
    with pytest.raises(BackupError, match="overwrite"):
        create_backup(d, tmp_path / "b.tar.gz")
    with pytest.raises(BackupError, match="not empty"):
        restore_backup(tmp_path / "b.tar.gz", d)


def _rewrite(
    archive: Path,
    out: Path,
    edit: dict[str, bytes | None],
    extra: list[tarfile.TarInfo] | None = None,
) -> None:
    with tarfile.open(archive) as src, tarfile.open(out, "w:gz") as dst:
        for m in src.getmembers():
            fh = src.extractfile(m)
            assert fh is not None
            data = fh.read()
            if m.name in edit:
                replacement = edit[m.name]
                if replacement is None:
                    continue
                data = replacement
            ti = tarfile.TarInfo(m.name)
            ti.size = len(data)
            dst.addfile(ti, io.BytesIO(data))
        for ti in extra or []:
            dst.addfile(ti, io.BytesIO(b"x"))


def test_tampered_file_is_refused_on_restore(tmp_path: Path) -> None:
    d = _data(tmp_path)
    create_backup(d, tmp_path / "b.tar.gz")
    _rewrite(tmp_path / "b.tar.gz", tmp_path / "t.tar.gz", {"consent.jsonl": b"tampered\n"})
    with pytest.raises(BackupError, match="checksum"):
        restore_backup(tmp_path / "t.tar.gz", tmp_path / "r")
    assert not (tmp_path / "r").exists() or not any((tmp_path / "r").iterdir())


def test_missing_or_extra_members_are_refused(tmp_path: Path) -> None:
    d = _data(tmp_path)
    create_backup(d, tmp_path / "b.tar.gz")
    _rewrite(tmp_path / "b.tar.gz", tmp_path / "m.tar.gz", {"consent.jsonl": None})
    with pytest.raises(BackupError, match="manifest"):
        restore_backup(tmp_path / "m.tar.gz", tmp_path / "r1")
    extra = tarfile.TarInfo("planted.txt")
    extra.size = 1
    _rewrite(tmp_path / "b.tar.gz", tmp_path / "e.tar.gz", {}, [extra])
    with pytest.raises(BackupError, match="manifest"):
        restore_backup(tmp_path / "e.tar.gz", tmp_path / "r2")


@pytest.mark.parametrize("name", ["../escape.txt", "/etc/passwd", "a/../../b"])
def test_path_traversal_members_are_refused(tmp_path: Path, name: str) -> None:
    arc = tmp_path / "evil.tar.gz"
    with tarfile.open(arc, "w:gz") as tar:
        blob = json.dumps({"format": "myrabbi-backup-v1", "files": {name: "0" * 64}}).encode()
        ti = tarfile.TarInfo("MANIFEST.json")
        ti.size = len(blob)
        tar.addfile(ti, io.BytesIO(blob))
        evil = tarfile.TarInfo(name)
        evil.size = 1
        tar.addfile(evil, io.BytesIO(b"x"))
    with pytest.raises(BackupError, match="unsafe"):
        restore_backup(arc, tmp_path / "r")
    assert not (tmp_path / "escape.txt").exists()


def test_a_broken_audit_chain_in_the_backup_fails_the_restore(tmp_path: Path) -> None:
    d = _data(tmp_path)
    lines = (d / "audit.jsonl").read_text().splitlines()
    rec = json.loads(lines[1])
    rec["body"]["outcome"] = "forged"
    lines[1] = json.dumps(rec, sort_keys=True)
    (d / "audit.jsonl").write_text("\n".join(lines) + "\n")
    create_backup(d, tmp_path / "b.tar.gz")  # a backup of an already-corrupt log is still made...
    with pytest.raises(AuditIntegrityError):  # ...but restoring it is refused
        restore_backup(tmp_path / "b.tar.gz", tmp_path / "r")
