"""Render a parity report to Markdown and store it. `FileReportSink` is the default `ReportSink`."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any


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
        "| Backend | Engine | Matched the baseline |",
        "| --- | --- | ---: |",
    ]
    by_backend = summary.get("by_backend", {})
    baseline = meta.get("baseline", "neo4j")
    for name, version in meta["backends"].items():
        tally = by_backend.get(name)
        matched = "baseline" if name == baseline else (f"{tally['matched']}/{tally['compared']}" if tally else "n/a")
        lines.append(f"| `{name}` | {version} | {matched} |")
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
    lines += ["", f"## Answered or refused, per user (baseline `{meta.get('baseline', 'neo4j')}`)", ""]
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
        lines.append("None. Every compared case matched the baseline.")
    return "\n".join(lines) + "\n"


class FileReportSink:
    """Writes `<stem>.json` and `<stem>.md` into a folder."""

    def __init__(self, results_dir: Path, stem: str = "parity-report") -> None:
        self._dir = results_dir
        self._stem = stem

    def write(self, report: Mapping[str, Any]) -> tuple[Path, ...]:
        self._dir.mkdir(parents=True, exist_ok=True)
        json_path = self._dir / f"{self._stem}.json"
        md_path = self._dir / f"{self._stem}.md"
        json_path.write_text(json.dumps(report, indent=2, sort_keys=False) + "\n")
        md_path.write_text(render_markdown(report))
        return json_path, md_path
