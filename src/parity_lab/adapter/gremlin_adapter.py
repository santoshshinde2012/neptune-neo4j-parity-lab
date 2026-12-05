"""Gremlin backend on Apache TinkerPop Gremlin Server, the local Neptune-shaped stand-in."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from gremlin_python.driver.driver_remote_connection import DriverRemoteConnection
from gremlin_python.process.anonymous_traversal import traversal
from gremlin_python.process.graph_traversal import __
from gremlin_python.process.traversal import P, T

from parity_lab.adapter.base import BackendError, QueryNotAvailable
from parity_lab.model import Row, Seed
from parity_lab.questions import Question


class GremlinAdapter:
    name = "gremlin"

    def __init__(self, url: str, timeout: float, version: str) -> None:
        self._url = url
        self._timeout_ms = int(timeout * 1000)
        self._version = version
        self._connection: Any = None

    def _g(self) -> Any:
        if self._connection is None:
            try:
                self._connection = DriverRemoteConnection(self._url, "g")
            except Exception as exc:
                raise BackendError("gremlin server is not reachable") from exc
        return traversal().with_(self._connection).with_("evaluationTimeout", self._timeout_ms)

    def supports(self, question: Question) -> bool:
        return question.gremlin is not None

    def load(self, seed: Seed) -> None:
        g = self._g()
        try:
            g.V().drop().iterate()
            for grp in seed.groups:
                g.add_v("Group").property(T.id, grp.id).property("name", grp.name).iterate()
            for d in seed.documents:
                (
                    g.add_v("Document")
                    .property(T.id, d.id)
                    .property("title", d.title)
                    .property("owner", d.owner)
                    .property("region", d.region)
                    .property("reviewed", d.reviewed)
                    .iterate()
                )
            # Embeddings are not loaded: vector search is out of scope for Neptune Database.
            for p in seed.passages:
                g.add_v("Passage").property(T.id, p.id).property("page", p.page).property("text", p.text).iterate()
            for e in seed.entities:
                g.add_v("Entity").property(T.id, e.id).property("name", e.name).property("kind", e.kind).iterate()
            for c in seed.communities:
                g.add_v("Community").property(T.id, c.id).property("name", c.name).iterate()

            def edge(label: str, source: str, target: str, edge_id: str, **props: Any) -> None:
                t = g.V(source).add_e(label).to(__.V(target)).property(T.id, edge_id)
                for key, value in props.items():
                    t = t.property(key, value)
                t.iterate()

            for group_id, doc_id in seed.group_reads():
                edge("CAN_READ", group_id, doc_id, f"{group_id}>{doc_id}")
            for p in seed.passages:
                edge("HAS_PASSAGE", p.doc, p.id, f"{p.doc}>{p.id}")
            for c in seed.communities:
                for member in c.members:
                    edge("IN_COMMUNITY", member, c.id, f"{member}>{c.id}")
            for passage_id, entity_id in seed.mentions():
                edge("MENTIONS", passage_id, entity_id, f"{passage_id}>{entity_id}")
            for f in seed.facts:
                edge(f.type, f.source, f.target, f.id, passage=f.passage, doc=f.doc)
        except BackendError:
            raise
        except Exception as exc:
            raise BackendError(f"gremlin load failed: {type(exc).__name__}") from exc

    def readable_documents(self, groups: Sequence[str]) -> set[str]:
        if not groups:
            return set()
        try:
            ids = (
                self._g()
                .V()
                .has_label("Group")
                .has("name", P.within(list(groups)))
                .out("CAN_READ")
                .id_()
                .dedup()
                .to_list()
            )
        except BackendError:
            raise
        except Exception as exc:
            raise BackendError(f"gremlin query failed: {type(exc).__name__}") from exc
        return {str(i) for i in ids}

    def run(self, question: Question, params: Mapping[str, Any]) -> list[Row]:
        if question.gremlin is None:
            raise QueryNotAvailable(f"{question.id} has no Gremlin form")
        try:
            return question.gremlin(self._g(), dict(params))
        except BackendError:
            raise
        except Exception as exc:
            raise BackendError(f"gremlin query failed: {type(exc).__name__}: {exc}") from exc

    def server_version(self) -> str:
        return f"Apache TinkerPop Gremlin Server {self._version} (TinkerGraph)"

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
