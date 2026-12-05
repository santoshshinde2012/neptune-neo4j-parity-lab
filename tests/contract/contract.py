"""The backend contract (Liskov): every GraphBackend must pass these tests, so any backend can stand in for another.

Subclass `BackendContract` and provide two fixtures:
- `backend`: a backend whose store holds the seed,
- `fresh_backend`: a factory for a new, unconnected instance (for lifecycle checks).
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from parity_lab.model import Row, Seed, citation_document
from parity_lab.ports import (
    Closeable,
    DocumentAccessPort,
    GraphBackend,
    GraphLoaderPort,
    GraphQueryPort,
    QueryNotAvailable,
)
from parity_lab.questions import QUESTIONS


def expected_reads(seed: Seed, group_name: str) -> set[str]:
    group_id = next(g.id for g in seed.groups if g.name == group_name)
    return {doc for gid, doc in seed.group_reads() if gid == group_id}


class BackendContract:
    def test_implements_every_port(self, backend: GraphBackend) -> None:
        for port in (GraphQueryPort, DocumentAccessPort, GraphLoaderPort, Closeable, GraphBackend):
            assert isinstance(backend, port), port.__name__

    def test_has_a_name_and_version(self, backend: GraphBackend) -> None:
        assert isinstance(backend.name, str) and backend.name
        assert isinstance(backend.server_version(), str) and backend.server_version()

    def test_no_groups_means_no_documents(self, backend: GraphBackend) -> None:
        assert backend.readable_documents([]) == set()

    def test_unknown_group_means_no_documents(self, backend: GraphBackend) -> None:
        assert backend.readable_documents(["no-such-group"]) == set()

    def test_group_reads_follow_the_graph_acl(self, backend: GraphBackend, seed: Seed) -> None:
        for group in seed.groups:
            assert backend.readable_documents([group.name]) == expected_reads(seed, group.name), group.name
        everyone = [g.name for g in seed.groups]
        assert backend.readable_documents(everyone) == {d.id for d in seed.documents}

    def test_unsupported_questions_raise(self, backend: GraphBackend) -> None:
        for q in QUESTIONS.values():
            if not backend.supports(q):
                with pytest.raises(QueryNotAvailable):
                    backend.run(q, {**q.params, "docs": ["D-001"]})

    def test_rows_are_well_formed_and_cite_only_allowed_documents(self, backend: GraphBackend, seed: Seed) -> None:
        docs = sorted(d.id for d in seed.documents)
        supported = [q for q in QUESTIONS.values() if backend.supports(q)]
        assert supported, "a backend must answer at least one question"
        for q in supported:
            rows = backend.run(q, {**q.params, "docs": docs})
            assert isinstance(rows, list), q.id
            for row in rows:
                assert isinstance(row, Row) and isinstance(row.answer, str), q.id
                assert all(citation_document(c) in docs for c in row.citations), q.id

    def test_every_hop_honors_the_docs_parameter(self, backend: GraphBackend, seed: Seed) -> None:
        for q in (q for q in QUESTIONS.values() if backend.supports(q)):
            for doc in seed.documents:
                rows = backend.run(q, {**q.params, "docs": [doc.id]})
                cited = {citation_document(c) for row in rows for c in row.citations}
                assert cited <= {doc.id}, (q.id, doc.id, cited)

    def test_empty_docs_return_no_rows(self, backend: GraphBackend) -> None:
        for q in (q for q in QUESTIONS.values() if backend.supports(q)):
            assert backend.run(q, {**q.params, "docs": []}) == [], q.id

    def test_close_is_idempotent(self, fresh_backend: Callable[[], GraphBackend]) -> None:
        instance = fresh_backend()
        instance.close()
        instance.close()
