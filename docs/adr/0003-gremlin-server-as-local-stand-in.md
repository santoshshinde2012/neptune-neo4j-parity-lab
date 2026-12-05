# 0003. Use TinkerPop Gremlin Server as the local Neptune Gremlin stand-in

Date: 2026-12-05. Status: Accepted.

## Context

Neptune has no local or container edition. Phase 1 must run on a laptop and in CI at no cost.

## Decision

Use Apache TinkerPop Gremlin Server 3.8.1 with an in-memory TinkerGraph. Neptune engine 1.5.0.x supports TinkerPop 3.8.0 to 3.8.1, so the Gremlin language level matches. The Neptune-ready openCypher text runs on Neo4j.

## Consequences

Results are Neptune-shaped, not Neptune. Differences in transaction behavior, query planning, limits, timeouts, IAM and performance are not covered. Every report carries a fidelity note, and phase 2 adds a short check against a real cluster.
