from __future__ import annotations

import json
import tempfile
from pathlib import Path

from parity_lab.audit import AuditLog
from parity_lab.auth import Principal
from parity_lab.model import Row
from parity_lab.questions import QUESTIONS
from parity_lab.report import FIDELITY_NOTE, render_markdown, run_parity, write_report
from parity_lab.service import AskService
from tests.conftest import FakeAdapter

READS = {"procurement": {"D-001"}}
PRINCIPALS = {"alice": Principal("a", "alice", ("procurement",)), "gina": Principal("g", "gina", ())}
SUBSET = {k: QUESTIONS[k] for k in ("Q02", "Q09", "Q13")}


def build(other_rows: list[Row], audit_dir: Path | None = None) -> AskService:
    base = [Row("Orion Ltd", ("D-001-P1",))]
    return AskService(
        {
            "neo4j": FakeAdapter("neo4j", READS, base),
            "neo4j-opencypher": FakeAdapter("neo4j-opencypher", READS, base),
            "gremlin": FakeAdapter("gremlin", READS, other_rows),
        },
        SUBSET,
        AuditLog((audit_dir or Path(tempfile.mkdtemp())) / "audit.jsonl"),
    )


def test_all_match(tmp_path: Path) -> None:
    report = run_parity(build([Row("Orion Ltd", ("D-001-P1",))]), PRINCIPALS, SUBSET, "1.5.0.1", "static")
    s = report["summary"]
    assert (s["portable"], s["rewrite"], s["blocked"]) == (1, 1, 1)
    assert s["cases_differed"] == 0
    # Q02: gremlin; Q09: opencypher + gremlin; Q13: gremlin is a fake that claims support, so 2 users x 4 cases
    assert s["cases_compared"] == 8
    assert report["meta"]["fidelity"] == FIDELITY_NOTE
    json_path, md_path = write_report(report, tmp_path)
    assert json.loads(json_path.read_text())["summary"] == s
    text = md_path.read_text()
    assert "| Need a rewrite | 1 |" in text
    assert "None. Every compared case matched" in text


def test_difference_is_reported() -> None:
    report = run_parity(build([Row("Someone Else", ("D-001-P1",))]), PRINCIPALS, SUBSET, "1.5.0.1", "static")
    assert report["summary"]["cases_differed"] > 0
    assert report["differences"][0]["user"] == "alice"
    assert "differs from the baseline" in render_markdown(report)
