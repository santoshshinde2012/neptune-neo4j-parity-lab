from __future__ import annotations

import json
from pathlib import Path

import pytest

from parity_lab.audit import AuditLog


def test_chain_verifies_and_survives_reopen(tmp_path: Path) -> None:
    path = tmp_path / "a" / "audit.jsonl"
    log = AuditLog(path)
    log.record("ask_answered", subject="s1", question="Q01")
    log.record("access_denied", subject="s2", reason="no_groups")
    AuditLog(path).record("ask_refused", subject="s3")
    assert AuditLog.verify(path) == (True, 3)


def test_tampering_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    for i in range(3):
        log.record("ask_answered", subject=f"s{i}")
    lines = path.read_text().splitlines()
    entry = json.loads(lines[1])
    entry["subject"] = "someone-else"
    lines[1] = json.dumps(entry, sort_keys=True)
    path.write_text("\n".join(lines) + "\n")
    assert AuditLog.verify(path) == (False, 1)


def test_removed_line_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    for i in range(3):
        log.record("ask_answered", subject=f"s{i}")
    lines = path.read_text().splitlines()
    path.write_text("\n".join([lines[0], lines[2]]) + "\n")
    assert AuditLog.verify(path)[0] is False


def test_secret_fields_are_refused(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    with pytest.raises(ValueError):
        log.record("x", token="abc")


def test_missing_file_is_intact(tmp_path: Path) -> None:
    assert AuditLog.verify(tmp_path / "none.jsonl") == (True, 0)
