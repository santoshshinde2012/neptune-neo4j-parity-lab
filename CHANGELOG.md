# Changelog

All notable changes to this project are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- Removed the GitHub Actions workflows (CI, Security, CodeQL, Scorecard) and the Dependabot `github-actions` entry, and dropped the CI and OpenSSF Scorecard badges. The checks now run locally: `make lint`, `make unit`, `make e2e` (once per profile), `make secrets-scan`, `make audit-deps`, `make scan-images`, `make sbom` and `make pre-commit`.
- Every runtime and dev dependency in `pyproject.toml` is now pinned to the exact version resolved in `uv.lock` (13 changed from a lower bound; gremlinpython was already pinned). Dependabot's uv updates still propose new versions.

### Fixed

- The README results table now shows 89.55 percent coverage for `PROFILE=neptune-local`, matching `docs/results.md` and the `coverage.xml` uploaded by the CI end-to-end job.

## [0.1.1] - 2026-12-06

### Added

- Branch protection on `main`: the CI, Security and CodeQL checks that run on pull requests must pass, the branch must be up to date, history must stay linear, and force pushes and deletion are blocked. Approving reviews are not required, and the rules are not enforced for administrators, because this is a one-maintainer repository (the Scorecard code-review check stays open by design).
- OpenSSF Scorecard badge in the README, next to the existing CI badge.

### Changed

- Dependabot uv bump to 0.13.13, and a rebuilt Neo4j 2026.10.2-community-trixie digest. Gremlin Server stays on 3.8.1, gremlinpython stays in lockstep, and Python stays on 3.12.
- Rechecked official image digests for Neo4j 2026.10.2, Keycloak 26.8.2 (including the 26.8.2-3 rebuild) and Gremlin Server 3.8.1: all three already match the latest published digest on their version line. Trivy counts are recorded in `docs/security/scan-findings.md`.

### Fixed

- `make e2e` now starts with `make reset`, so a Neo4j volume left by another clone (with another generated password) can no longer fail the health check.
- Dependabot ignores Gremlin Server and gremlinpython (pinned to the Neptune 1.5.0.1 TinkerPop line) and Python minor and major bumps.
- CodeQL findings from the first scan on main: the 503 log line no longer includes caller text (`py/log-injection`), and one test no longer calls the code under test inside an `assert`.

## [0.1.0] - 2026-12-06

First tagged release: the complete phase-1 proof of concept, run locally end to end.

### Added

- Parity lab: 18 access-scoped questions on Neo4j (Cypher baseline), Neo4j with Neptune-ready openCypher text, Apache TinkerPop Gremlin Server 3.8.1, an optional Floci Neptune emulation (`neptune-local`) and an in-memory reference backend.
- Static openCypher checker with 15 rules (NEP001 to NEP015) for Neptune engine 1.5.0.1, each linked to its AWS source.
- Deny-by-default authorization from Keycloak tokens, citation filtering, hash-chained audit log, JSON logs and Prometheus metrics.
- Retrieval-pivot leak probe (`make pivot`) and the guarded Q18 question.
- HTTP API with `/livez`, `/readyz`, `/ask`, `/questions` and `/metrics`; request IDs, one JSON error shape, per-subject rate limiting, bounded timeouts and retries, graceful shutdown.
- API container image (non-root, read-only file system) and compose profile `api` with `depends_on` health conditions.
- `make e2e` for the whole flow, `make config`, `make api-smoke`, `make audit-deps`, `make sbom`, `make scan-images`, `make secrets-scan` and `make pre-commit`.
- CI: lint, unit tests with a coverage gate, end-to-end runs for both profiles, API container build, scan and smoke test. Security workflows: gitleaks, pip-audit, dependency review, CodeQL, CycloneDX SBOMs, Trivy image scans and OpenSSF Scorecard. Dependabot for uv, GitHub Actions, Docker, Docker Compose and Terraform. Every action is pinned by commit SHA.
- Fail-fast settings validation with masked output.
- Docs: results, threat model, runbook, scan findings, ADRs 0001 to 0012, real terminal recordings (VHS) and Neo4j Browser screenshots.

[Unreleased]: https://github.com/santoshshinde2012/neptune-neo4j-parity-lab/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/santoshshinde2012/neptune-neo4j-parity-lab/releases/tag/v0.1.1
[0.1.0]: https://github.com/santoshshinde2012/neptune-neo4j-parity-lab/releases/tag/v0.1.0
