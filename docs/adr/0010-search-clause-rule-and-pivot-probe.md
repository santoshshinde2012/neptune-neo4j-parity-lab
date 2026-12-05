# 0010. A rule for the Neo4j SEARCH clause, and a retrieval-pivot probe

Date: 2026-12-05. Status: Accepted.

## Context

Neo4j 2026.09 added the Cypher 25 `SEARCH` clause for full-text and vector indexes, and the older index procedures are on their way out. The lab pins Neo4j 2026.10.2, whose default database language is Cypher 25, so the Q12 baseline can use the clause. We checked it live: `MATCH (node:Passage) SEARCH node IN (FULLTEXT INDEX passage_text FOR $term LIMIT 50) ...` runs on the pinned image and fails when prefixed with `CYPHER 5`. `SEARCH` is not in Neptune's openCypher clause list.

Separately, graph RAG has a known leak: a keyword match in a passage the user may read, then a graph hop through a mentioned entity to a fact that only a denied document supports. The backend contract test requires every hop of every product question to honor `$docs`, so a product question cannot show the leak on purpose.

## Decision

- Add checker rule NEP015: the `SEARCH` clause is not supported by Neptune openCypher. The fix text points to `CONTAINS` or OpenSearch. Q12's baseline moves to `SEARCH`; its openCypher and Gremlin forms are unchanged, so Q12 stays a rewrite.
- Add Q18, the guarded retrieval-pivot question, to the product set. It filters the seed passage and the hop by `$docs` and is portable.
- Keep the unguarded form as a probe (P01) outside the product question set. `parity pivot` (and `make pivot`) runs it on every enabled backend for every demo user, counts raw rows that cite a denied document, runs the rows through `DocumentAuthorizer.filter_rows`, and fails unless the raw leak is seen and nothing denied is left afterwards.

## Consequences

The checker has 15 rules. The pivot probe proves the last line of defense (citation filtering) on every backend, separately from the per-hop filters that the contract test already checks. The probe query is deliberately unsafe and must never be exposed through the API.

## Sources (read 2026-12-05)

- Neo4j Cypher manual, SEARCH clause: https://neo4j.com/docs/cypher-manual/current/clauses/search/
- Neptune openCypher compliance: https://docs.aws.amazon.com/neptune/latest/userguide/feature-opencypher-compliance.html
