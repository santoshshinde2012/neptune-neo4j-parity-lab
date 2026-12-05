"""Run every question for every demo user on every backend and compare against the Neo4j Cypher baseline."""

from __future__ import annotations

import json
import platform
from collections import Counter
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from parity_lab import __version__
from parity_lab.auth import Principal
from parity_lab.checker import classify
from parity_lab.questions import Question
from parity_lab.service import AskService

BASELINE = "neo4j"
FIDELITY_NOTE = (
    "Local results are Neptune-shaped, not Neptune. The Gremlin backend is Apache TinkerPop Gremlin Server with "
    "TinkerGraph, and the Neptune-ready openCypher text runs on Neo4j. The checker encodes documented Neptune limits "
    "but cannot prove a query runs on Neptune. No timing here is a Neptune benchmark."
)


def run_parity(
    service: AskService,
    principals: Mapping[str, Principal],
    questions: Mapping[str, Question],
    target_engine: str,
    principal_source: str,
) -> dict[str, Any]:
    question_rows: list[dict[str, Any]] = []
    differences: list[dict[str, Any]] = []
    cases = Counter[str]()
    for question in questions.values():
        cls = classify(question, target_engine)
        compared_backends = [
            b
            for b in service.backends
            if b != BASELINE
            and service.supports(question.id, b)
            and not (b == "neo4j-opencypher" and cls.kind != "rewrite")
        ]
        users: dict[str, Any] = {}
        matched = total = 0
        for username, principal in principals.items():
            baseline = service.ask(principal, question.id, BASELINE)
            entry: dict[str, Any] = {"baseline": baseline.status, "answers": len(baseline.answers), "backends": {}}
            for backend in compared_backends:
                other = service.ask(principal, question.id, backend)
                same = other.normalized() == baseline.normalized()
                total += 1
                matched += int(same)
                cases["matched" if same else "differed"] += 1
                if baseline.status == "refused":
                    cases["refusal_cases"] += 1
                entry["backends"][backend] = {"status": other.status, "match": same}
                if not same:
                    differences.append(
                        {
                            "question": question.id,
                            "user": username,
                            "backend": backend,
                            "baseline": baseline.normalized(),
                            "other": other.normalized(),
                        }
                    )
            users[username] = entry
        question_rows.append(
            {
                "id": question.id,
                "title": question.title,
                "classification": cls.kind,
                "expected": question.expected,
                "findings": [
                    {"rule": f.rule, "message": f.message, "fix": f.fix, "source": f.source} for f in cls.findings
                ],
                "rewrite_findings": [f.rule for f in cls.rewrite_findings],
                "compared_backends": compared_backends,
                "cases": {"compared": total, "matched": matched},
                "note": question.note,
                "users": users,
            }
        )

    kinds = Counter(q["classification"] for q in question_rows)
    return {
        "meta": {
            "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
            "lab_version": __version__,
            "target_neptune_engine": target_engine,
            "principals": principal_source,
            "backends": {b: service.adapter(b).server_version() for b in service.backends},
            "python": platform.python_version(),
            "fidelity": FIDELITY_NOTE,
        },
        "summary": {
            "questions": len(question_rows),
            "portable": kinds.get("portable", 0),
            "rewrite": kinds.get("rewrite", 0),
            "blocked": kinds.get("blocked", 0),
            "users": len(principals),
            "cases_compared": cases["matched"] + cases["differed"],
            "cases_matched": cases["matched"],
            "cases_differed": cases["differed"],
            "refusal_cases_compared": cases["refusal_cases"],
        },
        "questions": question_rows,
        "differences": differences,
    }


def render_markdown(report: Mapping[str, Any]) -> str:
    meta, summary = report["meta"], report["summary"]
    users = list(report["questions"][0]["users"]) if report["questions"] else []
    lines = [
        "# Parity report",
        "",
        f"Generated {meta['generated_at']} by lab version {meta['lab_version']}. "
        f"Checker target: Neptune engine {meta['target_neptune_engine']}. Principals from: {meta['principals']}.",
        "",
        f"> {meta['fidelity']}",
        "",
        "## Summary",
        "",
        "| Measure | Value |",
        "| --- | ---: |",
        f"| Questions | {summary['questions']} |",
        f"| Portable as written | {summary['portable']} |",
        f"| Need a rewrite | {summary['rewrite']} |",
        f"| Blocked in Neptune openCypher | {summary['blocked']} |",
        f"| Demo users | {summary['users']} |",
        f"| Cases compared with the baseline | {summary['cases_compared']} |",
        f"| Cases that matched | {summary['cases_matched']} |",
        f"| Cases that differed | {summary['cases_differed']} |",
        f"| Refusal cases compared | {summary['refusal_cases_compared']} |",
        "",
        "## Backends",
        "",
    ]
    lines += [f"- `{name}`: {version}" for name, version in meta["backends"].items()]
    lines += [
        "",
        "## Questions",
        "",
        "| ID | Question | Class | Checker findings | Compared on | Matched |",
        "| --- | --- | --- | --- | --- | ---: |",
    ]
    for q in report["questions"]:
        rules = ", ".join(f["rule"] for f in q["findings"]) or "none"
        compared = ", ".join(f"`{b}`" for b in q["compared_backends"]) or "baseline only"
        lines.append(
            f"| {q['id']} | {q['title']} | {q['classification']} | {rules} | {compared} | "
            f"{q['cases']['matched']}/{q['cases']['compared']} |"
        )
    lines += ["", "## Answered or refused, per user (Neo4j Cypher baseline)", ""]
    lines.append("| ID | " + " | ".join(users) + " |")
    lines.append("| --- | " + " | ".join("---" for _ in users) + " |")
    for q in report["questions"]:
        cells = []
        for u in users:
            entry = q["users"][u]
            mark = "answered" if entry["baseline"] == "answered" else "refused"
            if any(not b["match"] for b in entry["backends"].values()):
                mark += " (differs)"
            cells.append(mark)
        lines.append(f"| {q['id']} | " + " | ".join(cells) + " |")
    lines += ["", "## Checker findings", ""]
    for q in report["questions"]:
        for f in q["findings"]:
            lines.append(f"- {q['id']} `{f['rule']}`: {f['message']}. Fix: {f['fix']}.")
    notes = [q for q in report["questions"] if q["note"]]
    if notes:
        lines += ["", "## Notes", ""]
        lines += [f"- {q['id']}: {q['note']}" for q in notes]
    lines += ["", "## Differences", ""]
    if report["differences"]:
        for d in report["differences"]:
            lines.append(f"- {d['question']} for {d['user']} on `{d['backend']}` differs from the baseline.")
    else:
        lines.append("None. Every compared case matched the Neo4j Cypher baseline.")
    return "\n".join(lines) + "\n"


def write_report(report: Mapping[str, Any], results_dir: Path) -> tuple[Path, Path]:
    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / "parity-report.json"
    md_path = results_dir / "parity-report.md"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=False) + "\n")
    md_path.write_text(render_markdown(report))
    return json_path, md_path
