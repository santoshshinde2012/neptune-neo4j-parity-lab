from __future__ import annotations

from parity_lab.auth import Principal
from parity_lab.backends.memory import MemoryAdapter
from parity_lab.model import citation_document, load_seed
from parity_lab.pivot import PIVOT_PROBE, render_table, run_pivot_probe
from parity_lab.questions import QUESTIONS
from tests.conftest import SEED_DIR

ALICE = Principal("a", "alice", ("procurement",))
BOB = Principal("b", "bob", ("risk",))
GINA = Principal("g", "gina", ())


def memory() -> MemoryAdapter:
    return MemoryAdapter(load_seed(SEED_DIR))


def test_the_unfiltered_hop_really_reaches_denied_documents() -> None:
    backend = memory()
    allowed = backend.readable_documents(["procurement"])
    raw = backend.run(PIVOT_PROBE, {**PIVOT_PROBE.params, "docs": sorted(allowed)})
    denied = {citation_document(c) for r in raw for c in r.citations} - allowed
    assert denied == {"D-003", "D-004"}


def test_the_access_layer_blocks_the_pivot_for_every_user() -> None:
    result = run_pivot_probe({"memory": memory()}, {"alice": ALICE, "bob": BOB, "gina": GINA})
    by_user = {r["user"]: r for r in result["rows"]}
    assert by_user["alice"]["raw_rows_citing_denied"] > 0
    assert by_user["alice"]["denied_documents_seen_raw"] == ["D-003", "D-004"]
    assert by_user["bob"]["denied_documents_seen_raw"] == ["D-004"]
    assert by_user["gina"]["status"] == "refused" and by_user["gina"]["raw_rows"] == 0
    assert result["summary"]["denied_citations_after_filter"] == 0
    assert result["summary"]["raw_rows_citing_denied"] > 0
    assert "denied citations left after the access layer" in render_table(result)


def test_q18_filters_the_hop_in_the_query() -> None:
    backend = memory()
    allowed = backend.readable_documents(["procurement"])
    rows = backend.run(QUESTIONS["Q18"], {**QUESTIONS["Q18"].params, "docs": sorted(allowed)})
    assert rows
    assert all(citation_document(c) in allowed for r in rows for c in r.citations)
    assert "Orion Ltd RATED High" not in {r.answer for r in rows}


def test_probe_is_not_in_the_question_set() -> None:
    assert PIVOT_PROBE.id not in QUESTIONS
