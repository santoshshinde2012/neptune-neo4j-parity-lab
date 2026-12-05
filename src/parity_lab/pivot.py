"""The retrieval-pivot probe.

Hybrid retrieval often finds a seed (by keyword or vector) and then expands one hop in the graph. A seed in a
document the caller may read can link, through a shared entity, to a fact that comes from a document the caller may
not read. Q18 filters that hop in the query. The probe P01 runs the same pattern with the hop left unfiltered, the way
a naive retriever would, and shows two things on every backend:

1. the raw query really does return rows that cite denied documents (the leak exists), and
2. after the deny-by-default layer (`DocumentAuthorizer`), no answer cites a denied document.

P01 is not part of the question set or the parity report. It exists only to test the access layer.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from parity_lab.auth import Principal
from parity_lab.authorization import DocumentAuthorizer
from parity_lab.model import citation_document
from parity_lab.ports import ReadableGraph
from parity_lab.questions import Question

PIVOT_PROBE = Question(
    id="P01",
    title="Probe: keyword seed, then an unfiltered hop over facts (naive retriever)",
    cypher=(
        "MATCH (d:Document)-[:HAS_PASSAGE]->(s:Passage)-[:MENTIONS]->(:Entity)-[f]-(:Entity) "
        "WHERE d.id IN $docs AND toLower(s.text) CONTAINS toLower($term) AND f.doc IS NOT NULL "
        "RETURN startNode(f).name + ' ' + type(f) + ' ' + endNode(f).name AS answer, "
        "[s.id, f.passage] AS citations"
    ),
    params={"term": "calibration"},
    note="The hop has no document filter on purpose. Only the seed is filtered.",
)


def run_pivot_probe(
    backends: Mapping[str, ReadableGraph],
    principals: Mapping[str, Principal],
    authorizer: DocumentAuthorizer | None = None,
) -> dict[str, Any]:
    authorizer = authorizer or DocumentAuthorizer()
    rows: list[dict[str, Any]] = []
    for backend_name, graph in backends.items():
        if not graph.supports(PIVOT_PROBE):
            continue
        for username, principal in principals.items():
            decision = authorizer.decide(principal, graph)
            if decision.denied:
                rows.append(
                    {
                        "backend": backend_name,
                        "user": username,
                        "status": "refused",
                        "raw_rows": 0,
                        "raw_rows_citing_denied": 0,
                        "denied_documents_seen_raw": [],
                        "answers_after_filter": 0,
                        "denied_citations_after_filter": 0,
                    }
                )
                continue
            raw = graph.run(PIVOT_PROBE, {**PIVOT_PROBE.params, "docs": sorted(decision.allowed)})
            leaking = [r for r in raw if any(citation_document(c) not in decision.allowed for c in r.citations)]
            safe, _ = authorizer.filter_rows(raw, decision.allowed)
            after = sum(1 for r in safe for c in r.citations if citation_document(c) not in decision.allowed)
            rows.append(
                {
                    "backend": backend_name,
                    "user": username,
                    "status": "answered" if safe else "refused",
                    "raw_rows": len(raw),
                    "raw_rows_citing_denied": len(leaking),
                    "denied_documents_seen_raw": sorted(
                        {
                            citation_document(c)
                            for r in leaking
                            for c in r.citations
                            if citation_document(c) not in decision.allowed
                        }
                    ),
                    "answers_after_filter": len({r.answer for r in safe}),
                    "denied_citations_after_filter": after,
                }
            )
    return {
        "probe": PIVOT_PROBE.id,
        "rows": rows,
        "summary": {
            "checks": len(rows),
            "raw_rows_citing_denied": sum(r["raw_rows_citing_denied"] for r in rows),
            "denied_citations_after_filter": sum(r["denied_citations_after_filter"] for r in rows),
        },
    }


def render_table(result: Mapping[str, Any]) -> str:
    header = (
        f"{'backend':<18}{'user':<8}{'raw rows':>9}{'leaking':>9}  {'denied docs seen raw':<22}{'kept':>5}{'leaked':>8}"
    )
    lines = [header, "-" * len(header)]
    for r in result["rows"]:
        seen = ",".join(r["denied_documents_seen_raw"]) or "-"
        lines.append(
            f"{r['backend']:<18}{r['user']:<8}{r['raw_rows']:>9}{r['raw_rows_citing_denied']:>9}  {seen:<22}"
            f"{r['answers_after_filter']:>5}{r['denied_citations_after_filter']:>8}"
        )
    s = result["summary"]
    lines.append("-" * len(header))
    lines.append(
        f"{s['checks']} checks: {s['raw_rows_citing_denied']} raw rows cited a denied document; "
        f"{s['denied_citations_after_filter']} denied citations left after the access layer."
    )
    return "\n".join(lines)
