# 0009. Refresh the checker rules against the December 2026 Neptune docs

Date: 2026-12-05. Status: Accepted.

## Context

The rules were first written from the AWS compliance and migration pages. We re-read those pages, the engine release notes from 1.4.3.0 to 1.5.0.1, and the "openCypher extensions in Amazon Neptune" page on 2026-12-05.

What we confirmed:

- Neptune Database 1.5.0.1 (deployed from 2026-11-12) is the latest engine, so the lab's target is current. It reports openCypher version `Neptune-9.0.20190305-1.1` and supports TinkerPop 3.8.
- Procedure `CALL ... YIELD` is still unsupported. The one exception is Neptune's own `neptune.read()` (S3 Parquet and CSV, engine 1.4.7.0).
- `all()`, `any()`, `none()` and `single()` became native in 1.5.0.0 (rule NEP013 already handles this).
- Date, Duration, `^`, computed SKIP and LIMIT, dynamic `[]` keys, `shortestPath()`, MANDATORY MATCH and write UNION are still listed as unsupported.

What was wrong: rule NEP002 said that CALL subqueries are not supported. Neptune does support them. It accepts `CALL { WITH x ... }` (read-only) and rejects only the scope clause `CALL (x) { ... }`, `OPTIONAL CALL`, and updates inside the subquery.

## Decision

- NEP002 now flags only those three forms. A plain `CALL { WITH x MATCH ... RETURN ... }` passes.
- NEP001 no longer flags `neptune.*` procedures.
- The wording of NEP011 now says "not documented for Neptune", because we found no AWS page that either lists or rejects EXISTS, COUNT or COLLECT subqueries.
- Q10 still needs a rewrite, because its Neo4j form uses the `CALL () { ... }` scope clause. Its title now says so. We did not find AWS text on UNION inside a CALL subquery, so the rewrite keeps the UNWIND form, which the docs clearly support.

## Consequences

The Q10 result stays "rewrite", but the reason shown in reports is now accurate. Nothing in the lab will reject a valid Neptune `CALL { WITH x ... }` subquery. Only a real cluster can prove a query runs, so this stays a lint.

## Sources (read 2026-12-05)

- Engine releases: https://docs.aws.amazon.com/neptune/latest/userguide/engine-releases.html
- Compliance: https://docs.aws.amazon.com/neptune/latest/userguide/feature-opencypher-compliance.html
- Rewrites (CALL subqueries section): https://docs.aws.amazon.com/neptune/latest/userguide/migration-opencypher-rewrites.html
- Extensions (CALL subquery support, limits): https://docs.aws.amazon.com/neptune/latest/userguide/access-graph-opencypher-extensions.html
- neptune.read(): https://docs.aws.amazon.com/neptune/latest/userguide/access-graph-opencypher-21-extensions-s3-read.html
