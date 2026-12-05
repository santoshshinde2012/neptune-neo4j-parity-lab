# 0004. String IDs everywhere and access edges in the graph

Date: 2026-12-05. Status: Accepted.

## Context

Neptune assigns string IDs and accepts user-supplied string IDs. Neo4j internal IDs and `elementId` are not portable. Access rules must also be readable by every backend in the same way.

## Decision

- Every vertex has a stable, user-supplied string `id` (such as `D-001`, `D-001-P1`, `E-orion`). Gremlin Server uses the `ANY` ID manager so `T.id` keeps that string.
- Group to document access is modeled as `(:Group)-[:CAN_READ]->(:Document)` edges in the graph, loaded from the same seed file on every backend.
- Facts are edges that carry `doc` and `passage` properties, so a hop can be checked against `$docs` without a join.
- Passage IDs are `<document id>-P<n>`, so a citation maps back to its document.

## Consequences

The same seed and the same ACL give the same answers on every backend. Changing access means changing graph data, which is visible and auditable.
