# 0005. A static checker for Neptune openCypher limits

Date: 2026-12-05. Status: Accepted.

## Context

There is no local Neptune to run openCypher against, but AWS documents the differences between Neptune openCypher and Neo4j Cypher.

## Decision

A small rule-based checker strips string literals and comments, then matches 14 documented limits (procedures, unsupported CALL subquery forms, APOC, shortestPath, MANDATORY MATCH, LOAD CSV, `^`, computed SKIP and LIMIT, temporal types, dynamic property access, EXISTS/COUNT/COLLECT subqueries, write UNION, list predicates before engine 1.5.0.0, `elementId`). Each rule links to its AWS source and suggests a fix. A question is portable if its Cypher has no findings, rewrite if its openCypher form has none, and blocked otherwise.

## Consequences

The checker is fast, needs no Docker and runs with the unit tests. It is a guide, not a parser; it can miss limits AWS has not documented. The rewrites are still run on Neo4j and compared with the baseline, so a wrong rewrite shows up as a difference.

Update 2026-12-05: the CALL subquery rule was narrowed after a docs review. See [0009](0009-checker-rules-refresh-2026-12.md).
