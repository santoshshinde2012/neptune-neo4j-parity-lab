# Threat model: the access layer

This page looks at the part of the lab that decides who may read what: token checks, the readable-document set, per-hop query filters and citation filtering. It uses STRIDE and covers the retrieval pivot in detail. The lab is local and its data is synthetic, but the access layer is written as if the data were real, because that is the part a real app would copy.

## What we protect

- **Document content and facts derived from it.** A user must never get an answer, or a citation, from a document their groups cannot read.
- **The fact that a denied document exists.** Refusals look the same whatever the reason, and answers never include denied IDs.
- **Secrets.** Local passwords in `.env`, Keycloak tokens and the Neptune emulator keys.
- **The audit trail.** Who asked what, on which backend, and what was returned (IDs only).

## Trust boundaries

```mermaid
flowchart LR
  U[Caller] -- "1. bearer token over HTTP (127.0.0.1)" --> API[FastAPI /ask]
  KC[Keycloak] -- "2. JWKS (public keys)" --> API
  API -- "3. verified principal: subject + groups" --> AZ[DocumentAuthorizer]
  AZ -- "4. readable docs from Group-CAN_READ->Document edges" --> G[(Graph backend)]
  API -- "5. query with $docs on every hop" --> G
  G -- "6. rows with citations" --> AZ
  AZ -- "7. rows citing only readable docs" --> API
  API --> AUD[Audit chain, metrics, logs]
```

Boundary A is between the caller and the API (untrusted input: the token, the question ID and parameters). Boundary B is between the API and the graph (the graph is trusted for data but its query results are re-checked). Boundary C is between the API and Keycloak (trusted issuer, reached over the local network).

## STRIDE

| Threat | Example | Control in the lab | Where it is tested |
| --- | --- | --- | --- |
| **Spoofing** | Forged or expired token, token for another client, `alg: none` | RS256 only, signature checked against the realm JWKS, issuer, audience (`parity-api`) and expiry required; no token gives 401 before any graph work | `tests/unit/test_auth.py` (HS256 and `none` rejected), `test_api_unit.py`, `make api-smoke` (no-token case) |
| **Tampering** | Caller injects Cypher or Gremlin through a parameter; edits the audit log | Questions are a fixed catalog; parameters are validated by type and allow-list and passed as bound parameters, never concatenated. The audit log is a SHA-256 hash chain | `tests/unit/test_service.py`, `test_api_unit.py`, `tests/unit/test_audit.py`, `make audit-verify` |
| **Repudiation** | A user denies having asked a question | Every ask writes an audit entry (subject, question, backend, document IDs, outcome) and every log line carries a request ID | `tests/unit/test_audit.py`, `test_api_runtime.py` |
| **Information disclosure** | Retrieval pivot (below); a backend that forgets a hop filter; error messages that echo data; logs that print tokens | Deny by default; `$docs` on every hop; citation filtering as the last line; one refusal message; error envelope with no internals; log redaction; settings errors print the field name only | Contract suite on every backend, `make pivot`, `test_api_runtime.py`, `test_logs_config.py`, `test_resilience_config.py` |
| **Denial of service** | A caller floods `/ask`, or a slow backend ties up workers | Per-subject token bucket (`PARITY_RATE_LIMIT_PER_MINUTE`, 429 with `Retry-After`), query and connect timeouts, bounded retries | `test_resilience_config.py`, `test_api_runtime.py` |
| **Elevation of privilege** | A user with no groups gets data; group claims edited in the token; group in the token that the graph does not know | Groups come only from the verified token; readable docs come only from graph edges; an unknown group grants nothing; no groups means refusal | `tests/unit/test_authorization.py`, parity report refusal cases (gina) |

## The retrieval pivot

**The attack.** Graph RAG often starts with a keyword or vector match on a passage, then walks the graph from the entities that passage mentions. If the walk is not filtered, it reaches facts that only a denied document supports. The caller could read the starting passage, so a check on the start alone does not help.

**How the lab handles it.**

1. **Filter every hop.** Q18, the product form, filters the seed passage and the hop by `$docs`. The contract suite checks that every row of every product question cites only the documents passed in, on every backend.
2. **Filter the output.** `DocumentAuthorizer.filter_rows` drops any row whose citations point outside the readable set, whatever the query did.
3. **Prove the second line works.** The probe P01 (`make pivot`) runs the pivot with the hop filter removed on purpose. It must see the raw leak (24 rows in the default profile, 32 with `neptune-local`) and must leave 0 denied citations after filtering. It fails if either is not true, so the check cannot pass by accident.
4. **Never expose the probe.** P01 is not in the product question set and the API cannot run it.

![The pivot paths out of passage D-001-P1 in Neo4j Browser](images/neo4j-browser-pivot-path.png)

## Residual risks and what we accept

- **Unauthenticated floods.** The rate limit keys on the token subject, so it applies after the token check. Token checks are cheap (cached JWKS), and the API binds to 127.0.0.1. A real deployment should add a limit at the gateway or load balancer.
- **Keycloak password grant.** On for the local demo client only ([ADR 0006](adr/0006-dev-only-password-grant.md)).
- **Docker socket in Floci.** The optional `neptune-local` profile mounts it so Floci can start a container per cluster. Development machines only.
- **No TLS locally.** Everything is on 127.0.0.1. Phase 2 on real Neptune uses TLS and IAM signing.
- **Neo4j accepts things Neptune rejects.** The access checks are the same code on every backend, but phase 2 should repeat the pivot probe on a real cluster.
- **Third-party image CVEs.** See [security/scan-findings.md](security/scan-findings.md).
