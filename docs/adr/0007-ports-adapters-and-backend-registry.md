# 0007. Ports and adapters, a backend registry, and one composition root

Date: 2026-12-05. Status: Accepted. Refines 0002 and 0003.

## Context

Phase 1 worked, but the core knew too much: the question model carried Gremlin functions, the service did audit, metrics and logging inline, the parity runner named `neo4j-opencypher` in an `if`, and the CLI picked backends by name. Adding Floci as a backend would have meant edits in five places.

## Decision

- **Ports** (`parity_lab/ports.py`) are small protocols, one concern each: `GraphQueryPort`, `DocumentAccessPort`, `GraphLoaderPort`, `Closeable` (together `GraphBackend`), `AuditPort`, `AskObserver`, `TokenVerifierPort` and `ReportSink`. Consumers depend on the narrowest one they need; the ask path uses `ReadableGraph` (query plus access), the seeder uses the loader.
- **Single responsibility.** `authorization` holds the deny-by-default policy, `params` the parameter rules, `telemetry` the audit, metrics and logs, `service` only orchestrates, `parity` computes the report data and `report` renders and stores it.
- **Open/closed.** Backends register through the `parity_lab.backends` entry point group as `BackendSpec`s (name, factory, whether it owns data, which questions to compare). Engine-specific query forms live with their backend (Gremlin forms in `backends/gremlin_forms.py`), not in the question model. A new engine is a module plus one line in `pyproject.toml`.
- **Liskov.** `tests/contract/` holds one contract suite (ports implemented, ACL lookups match the seed, unsupported questions raise `QueryNotAvailable`, every row cites only the documents passed in, on every hop, close is idempotent). Every backend runs it: `memory` offline, the others against the live stack.
- **Dependency inversion.** `bootstrap.build_container` is the only place that picks concrete classes. The CLI and the API ask it for a container; tests pass fakes.

## Consequences

Adding `neptune-local` and an in-memory reference backend needed no edits to the service, parity runner or API. The cost is a little more indirection: one more file to read to see how a backend is built.
