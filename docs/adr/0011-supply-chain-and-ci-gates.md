# 0011. Supply-chain checks and CI gates

Date: 2026-12-06. Status: Accepted. Update: the GitHub Actions workflows this ADR describes (CI, Security, CodeQL, Scorecard) were later removed, and GitHub Actions is turned off for this repository. The same checks run locally with the `make` targets (`make lint`, `make unit`, `make e2e`, `make secrets-scan`, `make audit-deps`, `make scan-images`, `make sbom`) and the pre-commit hooks.

## Context

The lab is meant to be copied. If people copy it, they also copy its dependencies, its container images and its CI. Until now CI ran lint, tests and Terraform format only. Nothing checked for leaked secrets, known vulnerable packages, vulnerable images or unpinned actions. In March 2026 several tags of a widely used scanner action were moved to malicious commits, which showed again that a version tag is not a pin.

## Decision

- **Pin everything that runs.** Every GitHub Action is pinned by full commit SHA with the version in a comment. Container images in `docker-compose.yml` and both Dockerfiles are pinned by digest. The Trivy action is used at a release cut after the March 2026 incident, and the Trivy binary version is pinned too. gitleaks in CI is installed from a release tarball checked against a known SHA-256.
- **Least privilege.** Workflows default to `permissions: contents: read`; a job asks for more only when it needs it (CodeQL and Scorecard need `security-events: write`). `actions/checkout` runs with `persist-credentials: false`.
- **Gates that fail the build:** ruff and format, strict mypy, unit coverage of at least 78 percent and full-suite coverage of at least 88 percent, pre-commit hooks (including gitleaks and actionlint), end-to-end runs for both profiles, a Trivy scan of the API image that fails on fixable HIGH or CRITICAL findings, gitleaks on the full history, pip-audit on the locked dependencies, and dependency review on pull requests (fails on high severity).
- **Checks that report but do not fail:** Trivy scans of the third-party images the lab pins (Neo4j, Gremlin Server, Keycloak, Floci), written to the job summary; CodeQL (results in the Security tab); OpenSSF Scorecard; CycloneDX SBOMs of the repository and of the API image, uploaded as artifacts.
- **Updates.** Dependabot proposes weekly grouped updates for the uv lock file, GitHub Actions, Dockerfiles and Compose images, and monthly for Terraform. Dependabot's `uv` ecosystem is used instead of `pip` because `uv.lock` is the lock file.

## Consequences

- A leaked secret, a vulnerable locked package, an unpinned action or a fixable HIGH vulnerability in our own image stops a merge.
- Third-party images carry known HIGH findings in bundled Java libraries that we cannot fix without changing the version we compare against (for example Gremlin Server 3.8.1, which matches Neptune 1.5). They are reported, not gated, and listed in [security/scan-findings.md](../security/scan-findings.md).
- Pins need upkeep. Dependabot does that work, and a reviewer checks each bump.

## Sources (read 2026-12-06)

- GitHub, security hardening for GitHub Actions: https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions
- OpenSSF Scorecard checks: https://github.com/ossf/scorecard/blob/main/docs/checks.md
- Dependabot `uv` support: https://docs.github.com/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories
