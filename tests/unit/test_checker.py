from __future__ import annotations

import pytest

from parity_lab.checker import RULES, check, classify, neptune_text, strip_literals
from parity_lab.questions import QUESTIONS, Question

TARGET = "1.5.0.1"


def rules_for(cypher: str, engine: str = TARGET) -> set[str]:
    return {f.rule for f in check(cypher, engine)}


@pytest.mark.parametrize(
    ("cypher", "rule"),
    [
        ("CALL db.index.fulltext.queryNodes('x', $t) YIELD node RETURN node", "NEP001"),
        ("CALL apoc.help('x')", "NEP001"),
        ("CALL () { MATCH (n) RETURN n } RETURN n", "NEP002"),
        ("MATCH (a) CALL (a) { MATCH (a)-->(b) RETURN b } RETURN b", "NEP002"),
        ("MATCH (a) OPTIONAL CALL { WITH a MATCH (a)-->(b) RETURN b } RETURN b", "NEP002"),
        ("MATCH (a) CALL { WITH a CREATE (a)-[:R]->(:T) } RETURN a", "NEP002"),
        ("MATCH (a) CALL { WITH a MATCH (a)-->(b) SET b.seen = true RETURN b } RETURN b", "NEP002"),
        ("RETURN apoc.text.join(['a'], ',')", "NEP003"),
        ("MATCH p = shortestPath((a)-[*]-(b)) RETURN p", "NEP004"),
        ("MATCH p = allShortestPaths((a)-[*]-(b)) RETURN p", "NEP004"),
        ("MANDATORY MATCH (n) RETURN n", "NEP005"),
        ("LOAD CSV FROM 'file:///x.csv' AS row RETURN row", "NEP006"),
        ("RETURN 2 ^ 3", "NEP007"),
        ("MATCH (n) RETURN n LIMIT toInteger($n)", "NEP008"),
        ("MATCH (n) RETURN n SKIP toInteger(rand())", "NEP008"),
        ("MATCH (n) WHERE date(n.d) > date('2026-01-01') RETURN n", "NEP009"),
        ("RETURN duration('P1D')", "NEP009"),
        ("MATCH (n) RETURN n[$key]", "NEP010"),
        ("MATCH (n) RETURN n['name']", "NEP010"),
        ("MATCH (n) WHERE EXISTS { MATCH (n)-->() } RETURN n", "NEP011"),
        ("MATCH (n) RETURN COUNT { (n)-->() } AS c", "NEP011"),
        ("CREATE (a) RETURN a UNION CREATE (b) RETURN b", "NEP012"),
        ("MATCH (n) RETURN elementId(n)", "NEP014"),
        ("RETURN vector.similarity.cosine([1], [1])", "NEP014"),
        ("MATCH (n:Passage) SEARCH n IN (FULLTEXT INDEX passage_text FOR $t LIMIT 5) RETURN n", "NEP015"),
        ("MATCH (n:Passage) SEARCH n IN (VECTOR INDEX passage_embedding FOR $v LIMIT 3) SCORE AS s RETURN n", "NEP015"),
    ],
)
def test_rule_fires(cypher: str, rule: str) -> None:
    assert rule in rules_for(cypher)


@pytest.mark.parametrize(
    "cypher",
    [
        "MATCH (n:Entity {name: $name}) RETURN n.name AS answer LIMIT 5",
        "MATCH (n) RETURN n LIMIT $n",
        "MATCH (n) RETURN n SKIP 2 LIMIT 3",
        "MATCH (n) WHERE n.reviewed >= $since RETURN n",
        "MATCH (n) RETURN datetime('2026-01-01T00:00:00Z') AS t",
        "MATCH (n) WHERE n.id IN [$a, $b] RETURN [n.id] AS ids",
        "MATCH (a)-[r]->(b) RETURN a UNION MATCH (a)<-[r]-(b) RETURN a",
        "MATCH (n) RETURN n.text CONTAINS 'CALL apoc.x() shortestPath(' AS s",
        "MATCH (a) CALL { WITH a MATCH (a)-->(b) RETURN b ORDER BY b.name LIMIT 2 } RETURN a, b",
        "MATCH (a) CALL { WITH a MATCH (a)-->(b) RETURN b UNION WITH a MATCH (a)<--(b) RETURN b } RETURN b",
        "CALL neptune.read({source: 's3://bucket/x.csv', format: 'csv'}) YIELD row RETURN row",
        "MATCH (n) // CALL db.something()\nRETURN n",
        "MATCH p=(a)-[*1..2]-(b) WHERE all(r IN relationships(p) WHERE r.doc IN $docs) RETURN b",
    ],
)
def test_clean_queries_have_no_findings(cypher: str) -> None:
    assert rules_for(cypher) == set()


def test_list_predicates_need_engine_1_5() -> None:
    cypher = "MATCH (n) WHERE none(x IN n.tags WHERE x = 'a') RETURN n"
    assert rules_for(cypher, "1.4.8.1") == {"NEP013"}
    assert rules_for(cypher, "1.5.0.0") == set()


def test_call_subquery_with_with_import_is_accepted() -> None:
    cypher = "MATCH (p) CALL { WITH p MATCH (p)-->(c) RETURN c LIMIT 2 } RETURN p, c"
    assert rules_for(cypher) == set()


def test_call_procedure_and_call_subquery_are_told_apart() -> None:
    assert rules_for("CALL db.labels() YIELD label RETURN label") == {"NEP001"}
    assert rules_for("CALL { MATCH (n) RETURN n } RETURN n") == set()


def test_strip_literals_removes_strings_and_comments() -> None:
    assert "apoc" not in strip_literals("RETURN 'apoc.x()' /* apoc.y() */ // apoc.z()")


def test_every_rule_cites_an_aws_source() -> None:
    assert all(r.source.startswith("https://docs.aws.amazon.com/neptune/") for r in RULES)
    assert len({r.id for r in RULES}) == len(RULES)


def test_question_classifications_match_expectations() -> None:
    kinds = {q.id: classify(q, TARGET).kind for q in QUESTIONS.values()}
    assert kinds == {q.id: q.expected for q in QUESTIONS.values()}
    assert sorted(kinds.values()).count("portable") == 10
    assert sorted(kinds.values()).count("rewrite") == 6
    assert sorted(kinds.values()).count("blocked") == 2


def test_every_rewrite_is_clean_and_only_given_when_needed() -> None:
    for q in QUESTIONS.values():
        if q.opencypher is not None:
            assert check(q.cypher, TARGET), f"{q.id} has a rewrite it does not need"
            assert not check(q.opencypher, TARGET), f"{q.id} rewrite still has findings"


def test_older_engine_blocks_list_predicate_questions() -> None:
    assert classify(QUESTIONS["Q06"], "1.4.8.1").kind == "blocked"
    assert classify(QUESTIONS["Q08"], "1.4.8.1").kind == "blocked"


def test_neptune_text() -> None:
    assert neptune_text(QUESTIONS["Q02"], TARGET) == QUESTIONS["Q02"].cypher
    assert neptune_text(QUESTIONS["Q09"], TARGET) == QUESTIONS["Q09"].opencypher
    assert neptune_text(QUESTIONS["Q11"], TARGET) is None


def test_rewrite_with_findings_is_blocked() -> None:
    q = Question(id="X", title="x", cypher="MATCH (n) RETURN n[$k]", opencypher="CALL apoc.x()")
    result = classify(q, TARGET)
    assert result.kind == "blocked"
    assert {f.rule for f in result.rewrite_findings} == {"NEP001", "NEP003"}


def test_every_question_receives_the_access_filter() -> None:
    for q in QUESTIONS.values():
        assert "$docs" in q.cypher, q.id
        if q.opencypher:
            assert "$docs" in q.opencypher, q.id
