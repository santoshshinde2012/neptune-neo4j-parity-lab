# Best-practices audit (v0.1.0)

On 2026-12-06 the repository was checked against a list of common practices for a public, copyable service repo. This page lists each item, what was missing before, and what was done. Later update: the GitHub Actions workflows (CI, Security, CodeQL, Scorecard) were removed and GitHub Actions is turned off for this repository, so the checks below that ran in CI now run locally with the `make` targets and pre-commit. "Deferred" items have a reason and, where it applies, a pointer to the decision.

## Supply chain

| Item | Before | Now | Status |
| --- | --- | --- | --- |
| Dependabot | none | uv, GitHub Actions, Docker, Docker Compose (weekly, grouped), Terraform (monthly) in `.github/dependabot.yml` | Fixed |
| CodeQL | none | `codeql.yml`: Python and Actions, `security-and-quality` queries, on push, PR and weekly | Fixed |
| Secret scanning in CI | none | gitleaks on the full history (`security.yml`), as a pre-commit hook, and `make secrets-scan` | Fixed |
| Image scanning | none | Trivy: the API image is gated on fixable HIGH and CRITICAL; the pinned third-party images are reported in the job summary ([findings](security/scan-findings.md)) | Fixed |
| Python dependency audit | none | pip-audit on the hashed export of `uv.lock` (`make audit-deps`, CI) | Fixed |
| SBOM | none | CycloneDX SBOMs of the repo (`anchore/sbom-action`) and of the API image, uploaded as artifacts; `make sbom` locally | Fixed |
| Actions pinned, least privilege | tags, default token rights | every action pinned by SHA; `permissions: contents: read` by default; `persist-credentials: false` | Fixed |
| SECURITY.md | short | private reporting, scope, response time, practices, links to the threat model and findings | Fixed |
| OpenSSF Scorecard | none | `scorecard.yml` on main and weekly, results published; badge in the README | Fixed |
| Dependency review on PRs | none | `actions/dependency-review-action`, fails on high severity | Fixed |

## Code quality

| Item | Before | Now | Status |
| --- | --- | --- | --- |
| ruff lint and format | yes | unchanged, also in pre-commit | Already in place |
| Strict mypy | yes | unchanged, also in pre-commit | Already in place |
| Coverage threshold in CI | none | unit gate 78 percent (no Docker), full-suite gate 88 percent in both end-to-end jobs; current values in [results.md](results.md) | Fixed |
| pre-commit | none | `.pre-commit-config.yaml`: file hygiene, private-key check, ruff, mypy, gitleaks, actionlint; run in CI | Fixed |
| Lock file | `uv.lock` | unchanged; Docker and CI install with `--locked` | Already in place |
| Fail-fast typed config | partly | URL schemes, ranges, names and log level validated; exit code 2 with field names only; `make config` prints masked settings | Fixed |

## Runtime

| Item | Before | Now | Status |
| --- | --- | --- | --- |
| Health checks and `depends_on` conditions | health checks on services | plus the API container, which waits for `service_healthy` on Neo4j, Gremlin Server and Keycloak | Fixed |
| Non-root containers | upstream defaults | API image runs as 10001 on a read-only root file system; the Floci Gremlin image runs as `gremlin`; all services drop capabilities and set `no-new-privileges` | Fixed |
| Readiness vs liveness | one `/health` | `/livez` (and `/health`), `/readyz` with per-backend and Keycloak checks ([ADR 0012](adr/0012-api-runtime-hardening.md)) | Fixed |
| Structured errors | FastAPI defaults | one JSON error shape with stable codes and the request ID | Fixed |
| Request IDs in logs | none | `X-Request-ID` in and out, on every JSON log line | Fixed |
| Timeouts and retries | query timeout only | connect, acquisition and query timeouts; bounded retries with backoff; 503 when they run out | Fixed |
| Rate limiting | none | per-subject token bucket on `/ask`, 429 with `Retry-After`; in-process only (documented) | Fixed |
| Graceful shutdown | default | 10 second drain, backends closed, `api stopping` logged; checked by `make e2e` | Fixed |
| OpenTelemetry | none | not added: metrics, JSON logs with request IDs and the audit chain are enough for a one-process local lab ([ADR 0012](adr/0012-api-runtime-hardening.md)) | Deferred |

## Project hygiene

| Item | Before | Now | Status |
| --- | --- | --- | --- |
| CONTRIBUTING, CODE_OF_CONDUCT | yes | CONTRIBUTING now lists the gates and the release steps | Updated |
| CODEOWNERS | none | `.github/CODEOWNERS` | Fixed |
| Issue and PR templates | none | bug and feature forms, private security link, PR checklist | Fixed |
| CHANGELOG | none | Keep a Changelog format, `0.1.0` | Fixed |
| Tag and release | none | `v0.1.0` and `v0.1.1` tags, with GitHub releases from the changelog | Fixed |
| Branch protection on `main` | none | Required status checks (the CI, Security and CodeQL jobs that run on pull requests), branches must be up to date, linear history, no force pushes, no deletion. Approving reviews are not required, and the rules are not enforced for administrators (one-maintainer repo; Scorecard CodeReview stays open by design) | Fixed |
| FUNDING.yml and Buy Me a Coffee | yes | unchanged | Already in place |
| LICENSE | MIT | unchanged | Already in place |
| README quick start works verbatim | mostly | checked on a fresh clone for both profiles; `make e2e` runs the same steps | Fixed |

## Docs

| Item | Before | Now | Status |
| --- | --- | --- | --- |
| Architecture diagram | yes | adds the API container, `/readyz` and telemetry | Updated |
| Threat model | none | [threat-model.md](threat-model.md): STRIDE for the access layer and the retrieval pivot | Fixed |
| ADRs for new decisions | 0001 to 0010 | [0011](adr/0011-supply-chain-and-ci-gates.md) supply chain and CI gates, [0012](adr/0012-api-runtime-hardening.md) API runtime hardening | Fixed |
| Runbook | none | [runbook.md](runbook.md) | Fixed |
| Real snapshots | terminal pictures drawn from captured text | real terminal recordings with VHS; Neo4j Browser screenshots with readable captions | Fixed |

## Deferred, with reasons

- **OpenTelemetry tracing.** See above and ADR 0012.
- **Upstream image CVEs.** The Neo4j, Gremlin Server and Keycloak images still carry HIGH findings in bundled libraries. On 2026-12-06 the latest official digests were checked on each version line: Neo4j 2026.10.2-community-trixie, Keycloak 26.8.2 (the 26.8.2-3 rebuild shares the same digest) and Gremlin Server 3.8.1 already match what the repo pins. Gremlin Server stays on 3.8.1 because that is the TinkerPop line of Neptune 1.5. Reported in CI and listed in [security/scan-findings.md](security/scan-findings.md).
- **Real AWS (phase 2).** Needs the owner's go-ahead and a budget; see [results.md](results.md#phase-2-plan).
- **LocalStack.** Its Neptune emulation needs a paid plan, so Floci is used instead ([ADR 0008](adr/0008-floci-for-local-neptune.md)).
- **Signed container images and releases (cosign, SLSA provenance).** The API image is built in CI for scanning and smoke tests only; it is not published, so there is nothing to sign yet.
- **Required approving reviews.** Not turned on. This is a one-maintainer repository, and requiring a review would block the owner's own merges. The OpenSSF Scorecard CodeReview check stays open by design.
