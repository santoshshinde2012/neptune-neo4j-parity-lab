# 0002. Enforce access in the app layer, deny by default

Date: 2026-12-05. Status: Accepted.

## Context

Neo4j Community has no fine-grained, per-node security, and Neptune has no built-in record-level access control in its query languages. Neptune IAM controls who can reach the cluster, not which nodes a caller may read. Any portable design must enforce document access outside the database.

## Decision

- The app verifies a Keycloak access token (RS256, issuer, audience, expiry, subject) and reads the `groups` claim.
- It computes the readable document set from the graph's own `Group -CAN_READ-> Document` edges before any question runs. No groups or no documents means a refusal, and no query is sent.
- That set is passed as `$docs`, a parameter the caller can never set, and every question filters every hop with it.
- After the query, any row whose citation points at a document outside the set is dropped and recorded as `citation_blocked`.
- Every refusal returns the same message, so a caller cannot tell "hidden" from "does not exist".

## Consequences

The same rule runs on every backend, so parity covers security too. The cost is that every query must be written with `$docs`; a unit test checks this. A bug in a query is still caught by the post-filter.
