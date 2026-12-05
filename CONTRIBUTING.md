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
- New questions must take `$docs` and filter every hop, and must come with a Gremlin form or a clear reason why there is none.
- Never commit secrets, real company data or personal data. The seed data is made up on purpose.
- Record decisions that change the design as a new ADR in `docs/adr`.

## Commit messages

Use short, plain messages in the imperative mood, such as "Add rule for MANDATORY MATCH".
