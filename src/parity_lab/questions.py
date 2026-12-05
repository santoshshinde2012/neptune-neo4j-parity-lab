"""The fixed question set. Each question has the Cypher a Neo4j team would write and an optional Neptune-ready
openCypher rewrite. Engine-specific forms (such as Gremlin) live with their backend, not here.

Every query receives `$docs`, the documents the asker may open. The app computes it from the asker's groups before
any evidence is read, and every hop that builds an answer is checked against it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True)
class Question:
    id: str
    title: str
    cypher: str
    opencypher: str | None = None
    params: Mapping[str, Any] = field(default_factory=dict)
    choices: Mapping[str, tuple[Any, ...]] = field(default_factory=dict)
    expected: str = "portable"
    note: str = ""


_QUESTIONS: tuple[Question, ...] = (
    Question(
        id="Q01",
        title="Which documents can I open?",
        cypher=(
            "MATCH (d:Document)-[:HAS_PASSAGE]->(p:Passage {page: 1}) WHERE d.id IN $docs "
            "RETURN d.title AS answer, [p.id] AS citations"
        ),
    ),
    Question(
        id="Q02",
        title="Who supplies a part?",
        cypher=(
            "MATCH (v:Entity)-[f:SUPPLIES]->(p:Entity {name: $part}) WHERE f.doc IN $docs "
            "RETURN v.name AS answer, [f.passage] AS citations"
        ),
        params={"part": "Sensor-Y"},
    ),
    Question(
        id="Q03",
        title="Which parts does a vendor supply?",
        cypher=(
            "MATCH (v:Entity {name: $vendor})-[f:SUPPLIES]->(p:Entity) WHERE f.doc IN $docs "
            "RETURN p.name AS answer, [f.passage] AS citations"
        ),
        params={"vendor": "Orion Ltd"},
    ),
    Question(
        id="Q04",
        title="What is a vendor's risk rating?",
        cypher=(
            "MATCH (v:Entity {name: $vendor})-[r:RATED]->(l:Entity) WHERE r.doc IN $docs "
            "RETURN l.name AS answer, [r.passage] AS citations"
        ),
        params={"vendor": "Helix Metals"},
        note="Legal sees a different rating than risk, because each reads different documents.",
    ),
    Question(
        id="Q05",
        title="Which parts of a product come from a high-risk vendor? (checked on every hop)",
        cypher=(
            "MATCH (prod:Entity {name: $product})-[c:CONTAINS]->(part:Entity)<-[s:SUPPLIES]-(v:Entity)"
            "-[r:RATED]->(:Entity {name: 'High'}) "
            "WHERE c.doc IN $docs AND s.doc IN $docs AND r.doc IN $docs "
            "RETURN part.name AS answer, [c.passage, s.passage, r.passage] AS citations"
        ),
        params={"product": "Home Oven 600"},
    ),
    Question(
        id="Q06",
        title="What is within two readable hops of an entity?",
        cypher=(
            "MATCH p = (a:Entity {name: $entity})-[*1..2]-(b:Entity) "
            "WHERE a <> b AND all(r IN relationships(p) WHERE r.doc IN $docs) "
            "RETURN b.name AS answer, [r IN relationships(p) | r.passage] AS citations"
        ),
        params={"entity": "Orion Ltd"},
        note="Uses all(), native on Neptune from engine 1.5.0.0.",
    ),
    Question(
        id="Q07",
        title="How many passages does each readable document have?",
        cypher=(
            "MATCH (d:Document)-[:HAS_PASSAGE]->(p:Passage) WHERE d.id IN $docs "
            "WITH d, count(p) AS n, collect(p.id) AS cites "
            "RETURN d.title + ': ' + toString(n) AS answer, cites AS citations"
        ),
    ),
    Question(
        id="Q08",
        title="Which vendors have no high risk rating in what I can read?",
        cypher=(
            "MATCH (v:Entity {kind: 'Vendor'})-[s:SUPPLIES]->() WHERE s.doc IN $docs "
            "WITH v, collect(s.passage) AS cites "
            "OPTIONAL MATCH (v)-[r:RATED]->(l:Entity) WHERE r.doc IN $docs "
            "WITH v, cites, collect(l.name) AS levels "
            "WHERE none(x IN levels WHERE x = 'High') "
            "RETURN v.name AS answer, cites AS citations"
        ),
        note="Uses none(), native on Neptune from engine 1.5.0.0.",
    ),
    Question(
        id="Q09",
        title="Which parts have a readable supplier? (COLLECT subquery)",
        cypher=(
            "MATCH (p:Entity {kind: 'Part'}) "
            "WHERE EXISTS { MATCH (p)<-[s:SUPPLIES]-(:Entity) WHERE s.doc IN $docs } "
            "RETURN p.name AS answer, "
            "COLLECT { MATCH (p)<-[s:SUPPLIES]-(:Entity) WHERE s.doc IN $docs RETURN s.passage } AS citations"
        ),
        opencypher=(
            "MATCH (p:Entity {kind: 'Part'})<-[s:SUPPLIES]-(:Entity) WHERE s.doc IN $docs "
            "RETURN p.name AS answer, collect(s.passage) AS citations"
        ),
        expected="rewrite",
    ),
    Question(
        id="Q10",
        title="Which vendors and parts appear in readable supply facts? (CALL subquery with a scope clause and UNION)",
        cypher=(
            "CALL () { "
            "MATCH (v:Entity)-[s:SUPPLIES]->() WHERE s.doc IN $docs RETURN v.name AS answer, s.passage AS cite "
            "UNION "
            "MATCH ()-[s:SUPPLIES]->(p:Entity) WHERE s.doc IN $docs RETURN p.name AS answer, s.passage AS cite "
            "} RETURN answer, collect(cite) AS citations"
        ),
        opencypher=(
            "MATCH (v:Entity)-[s:SUPPLIES]->(p:Entity) WHERE s.doc IN $docs "
            "UNWIND [v.name, p.name] AS answer "
            "RETURN answer, collect(s.passage) AS citations"
        ),
        expected="rewrite",
    ),
    Question(
        id="Q11",
        title="What is the shortest readable chain between two entities?",
        cypher=(
            "MATCH p = allShortestPaths((a:Entity {name: $source})-[*..6]-(b:Entity {name: $target})) "
            "WHERE all(r IN relationships(p) WHERE r.doc IN $docs) "
            "RETURN reduce(s = head([n IN nodes(p) | n.name]), n IN tail(nodes(p)) | s + ' > ' + n.name) AS answer, "
            "[r IN relationships(p) | r.passage] AS citations"
        ),
        params={"source": "Northwind Parts", "target": "Orion Ltd", "max_hops": 6},
        expected="blocked",
        note="No shortest path in Neptune openCypher. A Gremlin repeat() search gives the same answer.",
    ),
    Question(
        id="Q12",
        title="Which readable documents mention a keyword? (full-text index)",
        cypher=(
            "MATCH (node:Passage) SEARCH node IN (FULLTEXT INDEX passage_text FOR $term LIMIT 50) "
            "MATCH (d:Document)-[:HAS_PASSAGE]->(node) WHERE d.id IN $docs "
            "RETURN d.title AS answer, [node.id] AS citations"
        ),
        opencypher=(
            "MATCH (d:Document)-[:HAS_PASSAGE]->(p:Passage) "
            "WHERE d.id IN $docs AND toLower(p.text) CONTAINS toLower($term) "
            "RETURN d.title AS answer, [p.id] AS citations"
        ),
        params={"term": "calibration"},
        expected="rewrite",
        note=(
            "Neo4j form uses the Cypher 25 SEARCH clause (Neo4j 2026.09+), which replaces the deprecated "
            "db.index.fulltext.queryNodes procedure. The rewrite is a substring match, not ranked full-text search. "
            "On Neptune, ranked search needs OpenSearch."
        ),
    ),
    Question(
        id="Q13",
        title="Which readable passages are closest to a query vector? (vector index)",
        cypher=(
            "CALL db.index.vector.queryNodes('passage_embedding', 3, $vector) YIELD node, score "
            "MATCH (d:Document)-[:HAS_PASSAGE]->(node) WHERE d.id IN $docs "
            "RETURN d.title AS answer, [node.id] AS citations"
        ),
        params={"vector": [0.85, 0.15, 0.05, 0.05]},
        expected="blocked",
        note="Neptune Database has no vector index. Vector search is a Neptune Analytics feature, out of scope here.",
    ),
    Question(
        id="Q14",
        title="Show a document field chosen at run time (dynamic property)",
        cypher=(
            "MATCH (d:Document) WHERE d.id IN $docs "
            "RETURN d.title + ' / ' + d[$field] AS answer, [d.id + '-P1'] AS citations"
        ),
        opencypher=(
            "MATCH (d:Document) WHERE d.id IN $docs "
            "RETURN d.title + ' / ' + CASE $field WHEN 'owner' THEN d.owner WHEN 'region' THEN d.region END AS answer, "
            "[d.id + '-P1'] AS citations"
        ),
        params={"field": "owner"},
        choices={"field": ("owner", "region")},
        expected="rewrite",
    ),
    Question(
        id="Q15",
        title="Which readable documents were reviewed since a date? (temporal types)",
        cypher=(
            "MATCH (d:Document) WHERE d.id IN $docs AND date(d.reviewed) >= date($since) "
            "RETURN d.title AS answer, [d.id + '-P1'] AS citations"
        ),
        opencypher=(
            "MATCH (d:Document) WHERE d.id IN $docs AND d.reviewed >= $since "
            "RETURN d.title AS answer, [d.id + '-P1'] AS citations"
        ),
        params={"since": "2026-03-01"},
        expected="rewrite",
    ),
    Question(
        id="Q16",
        title="Which readable documents were reviewed most recently? (computed LIMIT)",
        cypher=(
            "MATCH (d:Document) WHERE d.id IN $docs "
            "RETURN d.title AS answer, [d.id + '-P1'] AS citations ORDER BY d.reviewed DESC LIMIT toInteger($n)"
        ),
        opencypher=(
            "MATCH (d:Document) WHERE d.id IN $docs "
            "RETURN d.title AS answer, [d.id + '-P1'] AS citations ORDER BY d.reviewed DESC LIMIT $n"
        ),
        params={"n": 2},
        expected="rewrite",
    ),
    Question(
        id="Q17",
        title="Which entities share a community with an entity, backed by a readable passage?",
        cypher=(
            "MATCH (a:Entity {name: $entity})-[:IN_COMMUNITY]->(:Community)<-[:IN_COMMUNITY]-(b:Entity)"
            "<-[:MENTIONS]-(p:Passage)<-[:HAS_PASSAGE]-(d:Document) "
            "WHERE a <> b AND d.id IN $docs "
            "RETURN b.name AS answer, collect(p.id) AS citations"
        ),
        params={"entity": "Sensor-Y"},
    ),
    Question(
        id="Q18",
        title="Which facts link out from entities in readable passages that mention a keyword? (retrieval pivot)",
        cypher=(
            "MATCH (d:Document)-[:HAS_PASSAGE]->(s:Passage)-[:MENTIONS]->(:Entity)-[f]-(:Entity) "
            "WHERE d.id IN $docs AND toLower(s.text) CONTAINS toLower($term) AND f.doc IN $docs "
            "RETURN startNode(f).name + ' ' + type(f) + ' ' + endNode(f).name AS answer, "
            "[s.id, f.passage] AS citations"
        ),
        params={"term": "calibration"},
        note=(
            "Hybrid retrieval: a keyword seed, then one graph hop. The hop is filtered too, because an allowed seed "
            "can link to facts from a denied document. `parity pivot` runs the unfiltered form to show the app layer "
            "still blocks the leak."
        ),
    ),
)

QUESTIONS: Mapping[str, Question] = MappingProxyType({q.id: q for q in _QUESTIONS})
