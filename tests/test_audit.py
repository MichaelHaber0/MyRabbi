"""Audit log tamper evidence and PII guard rails."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from myrabbi.audit import AuditEvent, AuditLog
from myrabbi.errors import AuditIntegrityError


def test_chain_verifies_and_counts(audit: AuditLog) -> None:
    for i in range(3):
        audit.append(AuditEvent(kind="t", outcome="ok", detail={"i": i}))
    assert audit.verify() == 3


def test_editing_an_entry_breaks_the_chain(audit: AuditLog) -> None:
    for i in range(3):
        audit.append(AuditEvent(kind="t", outcome="ok", detail={"i": i}))
    lines = audit.path.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[1])
    rec["body"]["outcome"] = "approved"  # rewrite history
    lines[1] = json.dumps(rec, sort_keys=True, ensure_ascii=False)
    audit.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(AuditIntegrityError):
        audit.verify()


def test_deleting_an_entry_breaks_the_chain(audit: AuditLog) -> None:
    for i in range(3):
        audit.append(AuditEvent(kind="t", outcome="ok", detail={"i": i}))
    lines = audit.path.read_text(encoding="utf-8").splitlines()
    audit.path.write_text("\n".join([lines[0], lines[2]]) + "\n", encoding="utf-8")
    with pytest.raises(AuditIntegrityError):
        audit.verify()


def test_unwritable_log_fails_closed(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(AuditIntegrityError):
        AuditLog(blocker / "sub" / "audit.jsonl")  # parent is a file


def test_long_detail_values_are_truncated(audit: AuditLog) -> None:
    audit.append(AuditEvent(kind="t", outcome="ok", detail={"x": "A" * 5000}))
    assert "A" * 500 not in audit.path.read_text(encoding="utf-8")
