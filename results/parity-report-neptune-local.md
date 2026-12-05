# Parity report

Generated 2026-12-05T18:13:50+00:00 by lab version 0.1.0. Checker target: Neptune engine 1.5.0.1. Principals from: keycloak.

> Local results are Neptune-shaped, not Neptune. The Gremlin backends are Apache TinkerPop Gremlin Server with TinkerGraph (directly, or behind the Floci Neptune emulator), and the Neptune-ready openCypher text runs on Neo4j. The checker encodes documented Neptune limits but cannot prove a query runs on Neptune. No timing here is a Neptune benchmark.

## Summary

| Measure | Value |
| --- | ---: |
| Questions | 18 |
| Portable as written | 10 |
| Need a rewrite | 6 |
| Blocked in Neptune openCypher | 2 |
| Demo users | 7 |
| Cases compared with the baseline | 280 |
| Cases that matched | 280 |
| Cases that differed | 0 |
| Refusal cases compared | 78 |

## Backends

| Backend | Engine | Matched the baseline |
| --- | --- | ---: |
| `neo4j` | Neo4j/2026.10.2 | baseline |
| `neo4j-opencypher` | Neo4j/2026.10.2 | 42/42 |
| `gremlin` | Apache TinkerPop Gremlin Server 3.8.1 (TinkerGraph) | 119/119 |
| `neptune-local` | Floci 2.6.0 Neptune emulation, engine 1.5.0.1, Gremlin Server 3.8.1 behind the Floci proxy (SigV4-signed handshake, not verified) | 119/119 |

## Questions

| ID | Question | Class | Checker findings | Compared on | Matched |
| --- | --- | --- | --- | --- | ---: |
| Q01 | Which documents can I open? | portable | none | `gremlin`, `neptune-local` | 14/14 |
| Q02 | Who supplies a part? | portable | none | `gremlin`, `neptune-local` | 14/14 |
| Q03 | Which parts does a vendor supply? | portable | none | `gremlin`, `neptune-local` | 14/14 |
| Q04 | What is a vendor's risk rating? | portable | none | `gremlin`, `neptune-local` | 14/14 |
| Q05 | Which parts of a product come from a high-risk vendor? (checked on every hop) | portable | none | `gremlin`, `neptune-local` | 14/14 |
| Q06 | What is within two readable hops of an entity? | portable | none | `gremlin`, `neptune-local` | 14/14 |
| Q07 | How many passages does each readable document have? | portable | none | `gremlin`, `neptune-local` | 14/14 |
| Q08 | Which vendors have no high risk rating in what I can read? | portable | none | `gremlin`, `neptune-local` | 14/14 |
| Q09 | Which parts have a readable supplier? (COLLECT subquery) | rewrite | NEP011 | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q10 | Which vendors and parts appear in readable supply facts? (CALL subquery with a scope clause and UNION) | rewrite | NEP002 | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q11 | What is the shortest readable chain between two entities? | blocked | NEP004 | `gremlin`, `neptune-local` | 14/14 |
| Q12 | Which readable documents mention a keyword? (full-text index) | rewrite | NEP015 | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q13 | Which readable passages are closest to a query vector? (vector index) | blocked | NEP001 | baseline only | 0/0 |
| Q14 | Show a document field chosen at run time (dynamic property) | rewrite | NEP010 | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q15 | Which readable documents were reviewed since a date? (temporal types) | rewrite | NEP009 | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q16 | Which readable documents were reviewed most recently? (computed LIMIT) | rewrite | NEP008 | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q17 | Which entities share a community with an entity, backed by a readable passage? | portable | none | `gremlin`, `neptune-local` | 14/14 |
| Q18 | Which facts link out from entities in readable passages that mention a keyword? (retrieval pivot) | portable | none | `gremlin`, `neptune-local` | 14/14 |

## Answered or refused, per user (baseline `neo4j`)

| ID | alice | bob | carol | dave | erin | frank | gina |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Q01 | answered | answered | answered | answered | answered | answered | refused |
| Q02 | answered | answered | refused | refused | answered | answered | refused |
| Q03 | answered | answered | refused | refused | answered | answered | refused |
| Q04 | refused | answered | answered | refused | answered | refused | refused |
| Q05 | refused | answered | answered | refused | answered | refused | refused |
| Q06 | answered | answered | refused | refused | answered | answered | refused |
| Q07 | answered | answered | answered | answered | answered | answered | refused |
| Q08 | answered | refused | refused | answered | answered | answered | refused |
| Q09 | answered | answered | answered | answered | answered | answered | refused |
| Q10 | answered | answered | answered | answered | answered | answered | refused |
| Q11 | refused | refused | refused | refused | refused | answered | refused |
| Q12 | answered | answered | answered | answered | answered | answered | refused |
| Q13 | answered | answered | answered | answered | answered | answered | refused |
| Q14 | answered | answered | answered | answered | answered | answered | refused |
| Q15 | answered | answered | answered | answered | answered | answered | refused |
| Q16 | answered | answered | answered | answered | answered | answered | refused |
| Q17 | answered | answered | answered | answered | answered | answered | refused |
| Q18 | answered | answered | answered | answered | answered | answered | refused |

## Checker findings

- Q09 `NEP011`: EXISTS, COUNT and COLLECT subqueries are outside openCypher 9 and not documented for Neptune. Fix: Use a pattern match with WITH and collect().
- Q10 `NEP002`: Neptune CALL subqueries are read-only and take no scope clause or OPTIONAL. Fix: Import variables with a leading WITH inside CALL { WITH x ... }, or flatten with MATCH, WITH and UNWIND.
- Q11 `NEP004`: shortestPath() and allShortestPaths() are not supported. Fix: Use a Gremlin repeat() path search, or a later Neptune Analytics phase.
- Q12 `NEP015`: The SEARCH clause (Neo4j full-text and vector search, Cypher 25) is not in Neptune's clause list. Fix: Use a CONTAINS filter, or OpenSearch full-text search for ranked results.
- Q13 `NEP001`: CALL of a procedure is not supported (only Neptune's own neptune.read() is). Fix: Rewrite without the procedure, or move it to app code.
- Q14 `NEP010`: Dynamic property access with [] is not supported. Fix: Use CASE over an allowlist of keys.
- Q15 `NEP009`: Date, Duration and other temporal types are not supported. Fix: Store ISO 8601 strings or epoch numbers and compare those.
- Q16 `NEP008`: SKIP and LIMIT must be a literal or a plain parameter. Fix: Compute the number in the app first.

## Notes

- Q04: Legal sees a different rating than risk, because each reads different documents.
- Q06: Uses all(), native on Neptune from engine 1.5.0.0.
- Q08: Uses none(), native on Neptune from engine 1.5.0.0.
- Q11: No shortest path in Neptune openCypher. A Gremlin repeat() search gives the same answer.
- Q12: Neo4j form uses the Cypher 25 SEARCH clause (Neo4j 2026.09+), which replaces the deprecated db.index.fulltext.queryNodes procedure. The rewrite is a substring match, not ranked full-text search. On Neptune, ranked search needs OpenSearch.
- Q13: Neptune Database has no vector index. Vector search is a Neptune Analytics feature, out of scope here.
- Q18: Hybrid retrieval: a keyword seed, then one graph hop. The hop is filtered too, because an allowed seed can link to facts from a denied document. `parity pivot` runs the unfiltered form to show the app layer still blocks the leak.

## Differences

None. Every compared case matched the baseline.
