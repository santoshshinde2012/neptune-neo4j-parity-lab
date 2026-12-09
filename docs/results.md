# Proof of concept results

This page records what the lab showed when it was run end to end on a developer Mac. The final numbers come from `make e2e` and `make e2e PROFILE=neptune-local` on 2026-12-06, each on a fresh stack; both were repeated from a fresh `git clone` of main on 2026-12-06 (after the Dependabot merges of uv 0.13.13 and the rebuilt Neo4j 2026.10.2 image). The pictures in [`docs/images/`](images/) are real terminal recordings and browser screenshots of the running lab (see [Snapshots](#snapshots)).

> Local results are Neptune-shaped, not Neptune. The Gremlin backends run Apache TinkerPop Gremlin Server with TinkerGraph (directly, or behind the Floci Neptune emulator), and the Neptune-ready openCypher text runs on Neo4j. The checker encodes documented Neptune limits but cannot prove that a query runs on Neptune. No timing here is a Neptune benchmark.

## The short answer

| Measure | Default profile | `PROFILE=neptune-local` |
| --- | ---: | ---: |
| Questions | 18 | 18 |
| Portable as written on Neptune 1.5.0.1 | 10 | 10 |
| Need a rewrite | 6 | 6 |
| Blocked in Neptune openCypher | 2 | 2 |
| Cases compared with the Neo4j baseline | 161 | 280 |
| Cases that matched | 161 | 280 |
| Cases that differed | 0 | 0 |
| Refusal cases compared | 42 | 78 |
| Unit tests (`make unit`, no Docker) | 151 passed, coverage 79.83% (gate 78%) | same |
| All tests (`make test`) | 207 passed, 15 skipped | 222 passed |
| Coverage of `make test` (gate 88%) | 89.41% | 89.55% |
| API smoke (`make api-smoke`) | PASS on `neo4j` | PASS on `neo4j` and `neptune-local` |
| Graceful shutdown of the API | drained, backends closed | drained, backends closed |
| Retrieval-pivot checks | 21 | 28 |
| Raw pivot rows that cited a denied document | 24 | 32 |
| Denied citations left after the access layer | 0 | 0 |
| Audit chain (`make audit-verify`) | intact, 3489 entries | intact, 3196 entries |

The 15 skipped tests in the default profile are the `neptune-local` contract and integration tests. They run, and pass, under `PROFILE=neptune-local`.

## Method

1. Start the stack (`make up`, then `make up PROFILE=neptune-local`) and load the same synthetic graph into every enabled backend (`make seed`).
2. Run lint and strict types (`make lint`), the offline tests (`make unit`) and the full suite against the live stack (`make test`).
3. Run the parity matrix (`make report`). For every question and every one of the 7 demo users, the runner signs in through Keycloak, asks the question on the Neo4j Cypher baseline and on each other backend that has a form for it, and compares the cited answers. Users get their groups only from the Keycloak token. The report fails if a token's groups do not match the seed file.
4. Run the retrieval-pivot probe (`make pivot`, described below).
5. Check the audit log hash chain (`make audit-verify`).
6. Serve the HTTP API (`make serve`), wait for `/readyz`, and run `make api-smoke`: `/ask` as an allowed user, as a user with no groups, and with no token. Then stop the API with SIGTERM and check that it drained and closed its backends.
7. Separately, run the API as a container (`make api-up`, `make seed`, `make api-smoke API_URL=http://127.0.0.1:28090`) and scan it (`make scan-images`).

`make e2e` runs steps 1 to 6 in order on a fresh stack and stops it at the end. Run it once per profile: `make e2e` and `make e2e PROFILE=neptune-local`.

The openCypher checker classifies each question for the target engine `1.5.0.1` with 15 rules (NEP001 to NEP015). "Portable" means no rule fired. "Rewrite" means a rule fired and the lab carries a Neptune-ready form that gave the same answers. "Blocked" means Neptune openCypher has no supported way to express it today.

## Environment and versions

| Part | Version |
| --- | --- |
| Host | macOS on Apple silicon (arm64), Docker Engine 29.8.1 |
| Python tooling | Python 3.12.9, uv 0.12.4, pytest 9.2.0 |
| Neo4j | `neo4j:2026.10.2-community-trixie` (default language Cypher 25) |
| Gremlin Server | `tinkerpop/gremlin-server:3.8.1` (TinkerGraph) |
| Keycloak | `quay.io/keycloak/keycloak:26.8.2` |
| Neptune emulator | `floci/floci:2.6.0`, cluster engine `1.5.0.1`, IAM auth on, Gremlin Server 3.8.1 behind the Floci proxy |
| Checker target | Neptune Database engine 1.5.0.1 |

The service images are pinned by digest in `docker-compose.yml`.

## Per question

| ID | Question | Class | Rule | Compared on (neptune-local profile) | Matched |
| --- | --- | --- | --- | --- | ---: |
| Q01 | Which documents can I open? | portable | | `gremlin`, `neptune-local` | 14/14 |
| Q02 | Who supplies a part? | portable | | `gremlin`, `neptune-local` | 14/14 |
| Q03 | Which parts does a vendor supply? | portable | | `gremlin`, `neptune-local` | 14/14 |
| Q04 | What is a vendor's risk rating? | portable | | `gremlin`, `neptune-local` | 14/14 |
| Q05 | Which parts of a product come from a high-risk vendor? | portable | | `gremlin`, `neptune-local` | 14/14 |
| Q06 | What is within two readable hops of an entity? | portable | | `gremlin`, `neptune-local` | 14/14 |
| Q07 | How many passages does each readable document have? | portable | | `gremlin`, `neptune-local` | 14/14 |
| Q08 | Which vendors have no high risk rating in what I can read? | portable | | `gremlin`, `neptune-local` | 14/14 |
| Q09 | Which parts have a readable supplier? | rewrite | NEP011 (COLLECT and EXISTS subqueries) | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q10 | Which vendors and parts appear in readable supply facts? | rewrite | NEP002 (CALL scope clause, with UNION) | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q11 | What is the shortest readable chain between two entities? | blocked | NEP004 (shortestPath) | `gremlin`, `neptune-local` | 14/14 |
| Q12 | Which readable documents mention a keyword? | rewrite | NEP015 (SEARCH clause) | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q13 | Which readable passages are closest to a query vector? | blocked | NEP001 (vector index procedure) | baseline only | 0/0 |
| Q14 | Show a document field chosen at run time | rewrite | NEP010 (dynamic property) | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q15 | Which readable documents were reviewed since a date? | rewrite | NEP009 (temporal types) | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q16 | Which readable documents were reviewed most recently? | rewrite | NEP008 (computed LIMIT) | `neo4j-opencypher`, `gremlin`, `neptune-local` | 21/21 |
| Q17 | Which entities share a community with an entity? | portable | | `gremlin`, `neptune-local` | 14/14 |
| Q18 | Which facts link out from entities in readable passages that mention a keyword? (retrieval pivot) | portable | | `gremlin`, `neptune-local` | 14/14 |

"Blocked" is about Neptune openCypher. Q11 still runs through Gremlin (`repeat()` path search), which is why it is compared on the Gremlin backends. Q13 has no local Neptune form; vector search on Neptune would mean Neptune Analytics or OpenSearch, which is out of scope for phase 1.

### Q12 on the Neo4j 2026.10 SEARCH clause

The Neo4j baseline for Q12 now uses the Cypher 25 `SEARCH` clause instead of the older full-text procedure:

```cypher
MATCH (node:Passage)
  SEARCH node IN (FULLTEXT INDEX passage_text FOR $term LIMIT 50)
MATCH (d:Document)-[:HAS_PASSAGE]->(node)
WHERE d.id IN $docs
RETURN d.title AS answer, [node.id] AS citations
```

It runs on the pinned `neo4j:2026.10.2` image because the default database language there is Cypher 25. The same text fails if it is prefixed with `CYPHER 5`. `SEARCH` is not in Neptune's openCypher clause list, so the new rule NEP015 flags it and Q12 stays a rewrite. The openCypher form (`toLower(p.text) CONTAINS toLower($term)`) and the Gremlin form are unchanged, and both still match the baseline.

## Per backend

| Backend | Engine | Default profile | neptune-local profile | Average query time (local, not a benchmark) |
| --- | --- | ---: | ---: | ---: |
| `neo4j` | Neo4j 2026.10.2 | baseline | baseline | 4.1 ms (default), 4.4 ms (neptune-local) |
| `neo4j-opencypher` | Neo4j 2026.10.2 | 42/42 | 42/42 | 3.8 ms, 4.2 ms |
| `gremlin` | Gremlin Server 3.8.1 | 119/119 | 119/119 | 2.3 ms, 2.5 ms |
| `neptune-local` | Floci 2.6.0, engine 1.5.0.1 | not enabled | 119/119 | 4.2 ms |

Average query time is from the 2026-12-05 run: `parity_query_seconds_sum / parity_query_seconds_count` from `var/metrics.prom` after each `make report` (108 queries on `neo4j`, 102 on each Gremlin backend, 36 on `neo4j-opencypher`). It is a small graph on a laptop, so treat the numbers as a smoke check only.

## Access control

Every question goes through the same deny-by-default layer. The app reads the user's groups from a verified Keycloak token, works out the readable documents from the graph's own `Group -CAN_READ-> Document` edges, passes them into the query as `$docs`, and then drops any row whose citations point outside that set.

- **gina (no groups)** was refused on every question, on every backend, in both profiles. In the API capture she gets `"status": "refused"` with the same message any refusal gets.
- **No token** gives HTTP 401 before any graph work.
- **Refusal parity.** 42 refusal cases (default) and 78 (neptune-local) were compared across backends, and all matched the baseline.
- **Metrics.** `parity_denials_total{reason="no_groups"}` and `parity_denials_total{reason="invalid_token"}` count both kinds of refusal. `parity_citations_blocked_total` stayed at zero for the product questions, because every hop already honors `$docs`.

### Retrieval-pivot leak test

A retrieval pivot is the classic graph RAG leak: a keyword match lands in a passage the user may read, the graph then hops through an entity that passage mentions, and the hop reaches a fact that only a denied document supports. The lab tests it two ways.

- **Q18** is the product form. It filters both the seed passage and the hop by `$docs`, so it never reads denied evidence.
- **P01** (`parity pivot`, not part of the product question set) is the same pattern with the hop filter left out on purpose, so the raw query does reach denied facts. The probe then runs those rows through `DocumentAuthorizer.filter_rows` and counts what is left.

Results, the same on every backend:

| User | Raw rows | Rows citing a denied document | Denied documents seen in raw rows | Kept after the access layer | Denied citations after the access layer |
| --- | ---: | ---: | --- | ---: | ---: |
| alice | 13 | 2 | D-003, D-004 | 6 | 0 |
| bob | 13 | 1 | D-004 | 7 | 0 |
| carol | 8 | 2 | D-001, D-004 | 4 | 0 |
| dave | 8 | 1 | D-001 | 5 | 0 |
| erin | 13 | 1 | D-004 | 7 | 0 |
| frank | 13 | 1 | D-003 | 7 | 0 |
| gina | 0 | 0 | none (refused before the query) | 0 | 0 |

Default profile: 21 checks (3 backends times 7 users), 24 raw rows cited a denied document, 0 denied citations survived. With `neptune-local`: 28 checks, 32 raw rows, 0 survived. `parity pivot` exits non-zero if the probe stops seeing the raw leak (so the test cannot pass by accident) or if any denied citation survives. The same checks run in `tests/unit/test_pivot.py` (memory backend), `tests/integration/test_retrieval_pivot.py` (every live backend) and `tests/integration/test_neptune_local.py`.

## Snapshots

The terminal pictures are real terminal recordings made with [VHS](https://github.com/charmbracelet/vhs) 0.12.1 on the test Mac. Each tape in [`docs/tapes/`](tapes/) types the commands into a real shell, runs them against the running stack, and saves an animated GIF plus a PNG of the last frame. Some tapes pipe output through `tail` or `grep` to fit the window; nothing is edited afterwards. Re-record any of them with `vhs docs/tapes/<name>.tape`. The Neo4j Browser pictures are real browser screenshots of the lab's Neo4j instance, taken with headless Chromium through [`scripts/snapshots/neo4j-browser.js`](../scripts/snapshots/neo4j-browser.js), with readable captions set per label (passage ID, document title, entity name). Tokens and passwords never appear in them.

| Picture | What it shows |
| --- | --- |
| [`terminal-test-run.gif`](images/terminal-test-run.gif) ([png](images/terminal-test-run.png)) | `make lint` and `make test` with the coverage gate, default profile |
| [`terminal-parity-report.gif`](images/terminal-parity-report.gif) ([png](images/terminal-parity-report.png)) | `make seed` and `make report`, default profile |
| [`terminal-pivot-probe.gif`](images/terminal-pivot-probe.gif) ([png](images/terminal-pivot-probe.png)) | `make pivot`, default profile |
| [`terminal-audit-verify.gif`](images/terminal-audit-verify.gif) ([png](images/terminal-audit-verify.png)) | `make audit-verify` |
| [`api-ask-allowed-vs-denied.gif`](images/api-ask-allowed-vs-denied.gif) ([png](images/api-ask-allowed-vs-denied.png)) | `make serve` in the background, then `make api-smoke`: `/readyz`, alice answered, gina refused, no token 401 |
| [`prometheus-metrics.png`](images/prometheus-metrics.png) | `/metrics` after the smoke test: asks by status, denials by reason, query time, HTTP requests by route and code |
| [`neptune-local-floci-run.gif`](images/neptune-local-floci-run.gif) ([png](images/neptune-local-floci-run.png)) | `make up`, `seed`, `test`, `report` and `pivot` with `PROFILE=neptune-local`, from a stopped stack |
| [`neo4j-browser-graph.png`](images/neo4j-browser-graph.png) | Neo4j Browser: the seeded graph, zoomed to fit (32 nodes, 57 relationships, groups hidden) |
| [`neo4j-browser-pivot-path.png`](images/neo4j-browser-pivot-path.png) | Neo4j Browser: the pivot paths out of passage D-001-P1, all 7 nodes, with captions |

## Known gaps

- **Not Neptune.** No query here ran on a real Neptune cluster. Floci emulates the management API and the SigV4 handshake, but it does not check signatures, serve TLS, serve the `neptunedata` API, or serve openCypher over HTTPS. See [local-neptune-options.md](local-neptune-options.md).
- **openCypher is checked, not run, on Neptune.** The Neptune-ready openCypher text runs on Neo4j. Neo4j accepts things Neptune rejects, so a match there shows the rewrite gives the right answer, not that Neptune accepts it.
- **Undocumented features.** We found no AWS text that lists or rejects EXISTS, COUNT and COLLECT subqueries, or UNION inside a `CALL { ... }` subquery. The lab avoids both in its Neptune forms.
- **Timing.** Small synthetic graph, single laptop, warm caches. Not a benchmark.
- **Vector search (Q13)** has no local Neptune form.
- **Scanner findings in third-party images** are reported, not fixed; see [security/scan-findings.md](security/scan-findings.md).

## Phase 2 plan

Phase 2 is a short, time-boxed check on a real Neptune Database cluster (engine 1.5.0.1, smallest instance, IAM auth on, private subnet), using the disabled Terraform stub in [`infra/terraform`](../infra/terraform). It should answer the questions a local lab cannot:

1. **UNION inside CALL.** Run `CALL { WITH x MATCH ... RETURN ... UNION MATCH ... RETURN ... } RETURN ...` (read-only, no scope clause). If Neptune accepts it, Q10 can keep its UNION shape and only lose the scope clause; if not, keep the UNWIND rewrite. Record the error text either way.
2. **EXISTS, COUNT and COLLECT subqueries.** Run the Q09 baseline form and record whether Neptune accepts it, so NEP011 can say "supported" or "rejected" instead of "not documented".
3. **Every Neptune-ready form.** Run all `neo4j-opencypher` rewrites over HTTPS `/openCypher` and Bolt, and every Gremlin form over `wss://` with real IAM signing. Compare answers with the local baseline using the same parity runner (a `neptune` backend that reuses the `neptune-local` adapter with TLS and real credentials).
4. **Access control end to end.** Repeat the pivot probe and the refusal checks against the cluster. Confirm an unsigned connection is refused.
5. **Release-note checks.** Confirm the engine version and the openCypher version string, and settle the 1.4.7.1 date that differs between two AWS tables.
6. **Basic latency and cost.** Record p50 and p95 for each question and the cost of the session, then tear everything down the same day.

The exit criteria stay the same as phase 1: every case matches the baseline, no denied citation survives, and every "blocked" or "rewrite" result has a Neptune error message or an AWS source next to it.
