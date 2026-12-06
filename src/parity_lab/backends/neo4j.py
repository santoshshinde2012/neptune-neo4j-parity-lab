"""Neo4j backend. Runs either the original Cypher or the Neptune-ready openCypher text on Neo4j."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal

import neo4j
from neo4j import Driver, GraphDatabase, NotificationDisabledClassification, RoutingControl

from parity_lab.backends.registry import BackendContext, BackendSpec
from parity_lab.checker import neptune_text
from parity_lab.config import Settings
from parity_lab.model import Row, Seed
from parity_lab.ports import BackendError, QueryNotAvailable
from parity_lab.questions import Question

Dialect = Literal["cypher", "opencypher"]
_IDENT = re.compile(r"^[A-Z][A-Z_]*$")
_LABELS = ("Group", "Document", "Passage", "Entity", "Community")


def make_driver(settings: Settings) -> Driver:
    # Timeouts are bounded so a stopped database fails fast. execute_query retries transient errors (leader
    # changes, dropped connections) on its own for up to max_transaction_retry_time; we do not add a second loop.
    return GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password.get_secret_value()),
        notifications_disabled_classifications=[NotificationDisabledClassification.DEPRECATION],
        connection_timeout=settings.connect_timeout_seconds,
        connection_acquisition_timeout=settings.connect_timeout_seconds * 2,
        max_transaction_retry_time=settings.query_timeout_seconds,
    )


class Neo4jAdapter:
    def __init__(
        self,
        driver: Driver,
        database: str,
        dialect: Dialect,
        target_engine: str,
        timeout: float,
        *,
        owns_driver: bool = True,
    ) -> None:
        self.name = "neo4j" if dialect == "cypher" else "neo4j-opencypher"
        self._driver = driver
        self._owns_driver = owns_driver
        self._closed = False
        self._database = database
        self._dialect = dialect
        self._target_engine = target_engine
        self._timeout = timeout

    def _text(self, question: Question) -> str | None:
        if self._dialect == "cypher":
            return question.cypher
        return neptune_text(question, self._target_engine)

    def supports(self, question: Question) -> bool:
        return self._text(question) is not None

    def _write(self, query: str, **params: Any) -> None:
        self._driver.execute_query(
            neo4j.Query(query, timeout=60), parameters_=params, database_=self._database, routing_=RoutingControl.WRITE
        )

    def load(self, seed: Seed) -> None:
        try:
            self._write("MATCH (n) DETACH DELETE n")
            for label in _LABELS:
                self._write(
                    f"CREATE CONSTRAINT {label.lower()}_id IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE"
                )
            self._write("CREATE FULLTEXT INDEX passage_text IF NOT EXISTS FOR (p:Passage) ON EACH [p.text]")
            self._write(
                "CREATE VECTOR INDEX passage_embedding IF NOT EXISTS FOR (p:Passage) ON p.embedding "
                "OPTIONS {indexConfig: {`vector.dimensions`: 4, `vector.similarity_function`: 'cosine'}}"
            )
            self._write(
                "UNWIND $rows AS r MERGE (g:Group {id: r.id}) SET g.name = r.name",
                rows=[{"id": g.id, "name": g.name} for g in seed.groups],
            )
            self._write(
                "UNWIND $rows AS r MERGE (d:Document {id: r.id}) "
                "SET d.title = r.title, d.owner = r.owner, d.region = r.region, d.reviewed = r.reviewed",
                rows=[
                    {"id": d.id, "title": d.title, "owner": d.owner, "region": d.region, "reviewed": d.reviewed}
                    for d in seed.documents
                ],
            )
            self._write(
                "UNWIND $rows AS r MATCH (g:Group {id: r.group}) MATCH (d:Document {id: r.doc}) "
                "MERGE (g)-[:CAN_READ]->(d)",
                rows=[{"group": g, "doc": d} for g, d in seed.group_reads()],
            )
            self._write(
                "UNWIND $rows AS r MATCH (d:Document {id: r.doc}) MERGE (p:Passage {id: r.id}) "
                "SET p.page = r.page, p.text = r.text, p.embedding = r.embedding MERGE (d)-[:HAS_PASSAGE]->(p)",
                rows=[
                    {"id": p.id, "doc": p.doc, "page": p.page, "text": p.text, "embedding": list(p.embedding)}
                    for p in seed.passages
                ],
            )
            self._write(
                "UNWIND $rows AS r MERGE (e:Entity {id: r.id}) SET e.name = r.name, e.kind = r.kind",
                rows=[{"id": e.id, "name": e.name, "kind": e.kind} for e in seed.entities],
            )
            self._write(
                "UNWIND $rows AS r MERGE (c:Community {id: r.id}) SET c.name = r.name "
                "WITH c, r UNWIND r.members AS m MATCH (e:Entity {id: m}) MERGE (e)-[:IN_COMMUNITY]->(c)",
                rows=[{"id": c.id, "name": c.name, "members": list(c.members)} for c in seed.communities],
            )
            self._write(
                "UNWIND $rows AS r MATCH (p:Passage {id: r.passage}) MATCH (e:Entity {id: r.entity}) "
                "MERGE (p)-[:MENTIONS]->(e)",
                rows=[{"passage": p, "entity": e} for p, e in seed.mentions()],
            )
            for rel_type in sorted({f.type for f in seed.facts}):
                if not _IDENT.match(rel_type):
                    raise ValueError(f"unsafe relationship type {rel_type!r}")
                rows = [
                    {"id": f.id, "source": f.source, "target": f.target, "passage": f.passage, "doc": f.doc}
                    for f in seed.facts
                    if f.type == rel_type
                ]
                self._write(
                    "UNWIND $rows AS r MATCH (a:Entity {id: r.source}) MATCH (b:Entity {id: r.target}) "
                    f"MERGE (a)-[f:{rel_type} {{id: r.id}}]->(b) SET f.passage = r.passage, f.doc = r.doc",
                    rows=rows,
                )
            self._write("CALL db.awaitIndexes(60)")
        except neo4j.exceptions.Neo4jError as exc:
            raise BackendError(f"neo4j load failed: {exc.code}") from exc
        except neo4j.exceptions.DriverError as exc:
            raise BackendError("neo4j is not reachable") from exc

    def readable_documents(self, groups: Sequence[str]) -> set[str]:
        if not groups:
            return set()
        records = self._read(
            "MATCH (g:Group)-[:CAN_READ]->(d:Document) WHERE g.name IN $groups RETURN DISTINCT d.id AS id",
            {"groups": list(groups)},
        )
        return {str(r["id"]) for r in records}

    def _read(self, text: str, params: Mapping[str, Any]) -> list[neo4j.Record]:
        try:
            records, _, _ = self._driver.execute_query(
                neo4j.Query(text, timeout=self._timeout),
                parameters_=dict(params),
                database_=self._database,
                routing_=RoutingControl.READ,
            )
        except neo4j.exceptions.Neo4jError as exc:
            raise BackendError(f"neo4j query failed: {exc.code}") from exc
        except neo4j.exceptions.DriverError as exc:
            raise BackendError("neo4j is not reachable") from exc
        return list(records)

    def run(self, question: Question, params: Mapping[str, Any]) -> list[Row]:
        text = self._text(question)
        if text is None:
            raise QueryNotAvailable(f"{question.id} has no form for {self.name}")
        rows = []
        for record in self._read(text, params):
            answer = record["answer"]
            if answer is None:
                continue
            citations = tuple(str(c) for c in (record["citations"] or []) if c is not None)
            rows.append(Row(str(answer), citations))
        return rows

    def server_version(self) -> str:
        info = self._driver.get_server_info()
        return str(info.agent)

    def close(self) -> None:
        if self._owns_driver and not self._closed:
            self._driver.close()
        self._closed = True


def _shared_driver(ctx: BackendContext) -> Driver:
    return ctx.resources.get("neo4j-driver", lambda: make_driver(ctx.settings), lambda d: d.close())


def _build(dialect: Dialect) -> Callable[[BackendContext], Neo4jAdapter]:
    def factory(ctx: BackendContext) -> Neo4jAdapter:
        s = ctx.settings
        return Neo4jAdapter(
            _shared_driver(ctx), s.neo4j_database, dialect, s.target_engine, s.query_timeout_seconds, owns_driver=False
        )

    return factory


CYPHER = BackendSpec(
    name="neo4j",
    factory=_build("cypher"),
    description="Neo4j running the original Cypher (the baseline)",
)
OPENCYPHER = BackendSpec(
    name="neo4j-opencypher",
    factory=_build("opencypher"),
    description="Neo4j running the Neptune-ready openCypher text chosen by the checker",
    owns_data=False,
    compare="rewrite",
)
