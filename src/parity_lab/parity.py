"""The parity runner: every question, for every demo user, on every backend, compared with the baseline backend.

It computes the report data only. Rendering and storage live in `report`."""

from __future__ import annotations

import platform
from collections import Counter
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Literal

from parity_lab import __version__
from parity_lab.auth import Principal
from parity_lab.checker import classify
from parity_lab.questions import Question
from parity_lab.service import AskService

CompareScope = Literal["all", "rewrite"]
FIDELITY_NOTE = (
    "Local results are Neptune-shaped, not Neptune. The Gremlin backends are Apache TinkerPop Gremlin Server with "
    "TinkerGraph (directly, or behind the Floci Neptune emulator), and the Neptune-ready openCypher text runs on "
    "Neo4j. The checker encodes documented Neptune limits but cannot prove a query runs on Neptune. No timing here is "
    "a Neptune benchmark."
)


def run_parity(
    service: AskService,
    principals: Mapping[str, Principal],
    questions: Mapping[str, Question],
    target_engine: str,
    principal_source: str,
    *,
    baseline: str = "neo4j",
    scopes: Mapping[str, CompareScope] | None = None,
) -> dict[str, Any]:
    """Compare each backend with `baseline`. A backend whose scope is "rewrite" is compared only on questions that
    need a rewrite (on the others it would run the same text as the baseline)."""
    scope = dict(scopes or {})
    question_rows: list[dict[str, Any]] = []
    differences: list[dict[str, Any]] = []
    cases = Counter[str]()
    per_backend: dict[str, Counter[str]] = {}
    for question in questions.values():
        cls = classify(question, target_engine)
        compared_backends = [
            b
            for b in service.backends
            if b != baseline
            and service.supports(question.id, b)
            and (scope.get(b, "all") == "all" or cls.kind == "rewrite")
        ]
        users: dict[str, Any] = {}
        matched = total = 0
        for username, principal in principals.items():
            base = service.ask(principal, question.id, baseline)
            entry: dict[str, Any] = {"baseline": base.status, "answers": len(base.answers), "backends": {}}
            for backend in compared_backends:
                other = service.ask(principal, question.id, backend)
                same = other.normalized() == base.normalized()
                total += 1
                matched += int(same)
                cases["matched" if same else "differed"] += 1
                tally = per_backend.setdefault(backend, Counter())
                tally["compared"] += 1
                tally["matched"] += int(same)
                if base.status == "refused":
                    cases["refusal_cases"] += 1
                entry["backends"][backend] = {"status": other.status, "match": same}
                if not same:
                    differences.append(
                        {
                            "question": question.id,
                            "user": username,
                            "backend": backend,
                            "baseline": base.normalized(),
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
            "baseline": baseline,
            "backends": {b: service.backend(b).server_version() for b in service.backends},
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
            "by_backend": {
                b: {"compared": t["compared"], "matched": t["matched"]} for b, t in sorted(per_backend.items())
            },
        },
        "questions": question_rows,
        "differences": differences,
    }
