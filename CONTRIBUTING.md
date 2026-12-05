# Contributing

Thanks for taking the time to help.

## Setup

```bash
uv sync
make unit        # no Docker needed
make up && make seed
make test        # unit and integration
make lint        # ruff and strict mypy
```

## Guidelines

- Keep pull requests small and focused. Add or update tests with each change.
- `make lint` and `make test` must pass. CI runs both.
- New Neptune checker rules need a link to the AWS page that documents the limit.
- New questions must take `$docs` and filter every hop, and should get a Gremlin form in `src/parity_lab/backends/gremlin_forms.py` or a clear reason why there is none.
- New backends: add a module under `src/parity_lab/backends/` that exposes a `BackendSpec`, add one line to `[project.entry-points."parity_lab.backends"]` in `pyproject.toml`, and make it pass the contract suite in `tests/contract/` (subclass `BackendContract`). Do not edit the service, parity runner, CLI or API for a new backend.
- Never commit secrets, real company data or personal data. The seed data is made up on purpose.
- Record decisions that change the design as a new ADR in `docs/adr`.

## Commit messages

Use short, plain messages in the imperative mood, such as "Add rule for MANDATORY MATCH".
