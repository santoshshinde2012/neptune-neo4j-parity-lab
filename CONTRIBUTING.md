# Contributing

Thanks for taking the time to help. Please read the [Code of Conduct](CODE_OF_CONDUCT.md) first.

## Setup

```bash
uv sync
uvx pre-commit install   # ruff, whitespace, YAML, gitleaks, actionlint and mypy before each commit
make unit                # no Docker needed; enforces the unit coverage gate
make e2e                 # the whole flow on a fresh stack, then stops it
```

Day to day you can also run the steps one by one: `make up`, `make seed`, `make test`, `make report`, `make pivot`, `make audit-verify`, `make down`. See `make help` and the [runbook](docs/runbook.md).

## Quality gates

CI runs all of these on every pull request, and they must pass before merge:

- `make lint`: ruff (lint and format) and strict mypy.
- `make unit`: unit and offline contract tests, coverage at least 78 percent.
- `make e2e` and `make e2e PROFILE=neptune-local`: the full suite with coverage at least 88 percent, the parity report, the pivot probe, the audit chain check and an API smoke test.
- The API container is built, scanned with Trivy (fixable HIGH or CRITICAL findings fail the build) and smoke tested.
- Security workflow: gitleaks, pip-audit, dependency review and a CycloneDX SBOM. CodeQL runs separately.

Before you push: `make lint unit`, and `make audit-deps secrets-scan` if you changed dependencies.

## Guidelines

- Keep pull requests small and focused. Add or update tests with each change.
- New Neptune checker rules need a link to the AWS page that documents the limit.
- New questions must take `$docs` and filter every hop, and should get a Gremlin form in `src/parity_lab/backends/gremlin_forms.py` or a clear reason why there is none.
- New backends: add a module under `src/parity_lab/backends/` that exposes a `BackendSpec`, add one line to `[project.entry-points."parity_lab.backends"]` in `pyproject.toml`, and make it pass the contract suite in `tests/contract/` (subclass `BackendContract`). Do not edit the service, parity runner, CLI or API for a new backend.
- New GitHub Actions must be pinned by full commit SHA with a version comment, and jobs must declare the smallest `permissions` they need.
- New container images must be pinned by digest.
- Never commit secrets, real company data or personal data. The seed data is made up on purpose.
- Record decisions that change the design as a new ADR in `docs/adr`, and add a line to `CHANGELOG.md` under "Unreleased".

## Releases

Versions follow [Semantic Versioning](https://semver.org/). To release: move the "Unreleased" entries in `CHANGELOG.md` under a new version heading, bump `version` in `pyproject.toml`, merge, then tag `vX.Y.Z` on `main` and publish a GitHub release with the changelog section as notes.

## Commit messages

Use short, plain messages in the imperative mood, such as "Add rule for MANDATORY MATCH".
