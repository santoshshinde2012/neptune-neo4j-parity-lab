# Neptune vs Neo4j parity lab

[![CI](https://github.com/santoshshinde2012/neptune-neo4j-parity-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/santoshshinde2012/neptune-neo4j-parity-lab/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/santoshshinde2012/neptune-neo4j-parity-lab/badge)](https://scorecard.dev/viewer/?uri=github.com/santoshshinde2012/neptune-neo4j-parity-lab)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A small, local lab that answers one question before any cloud spend: **if a graph app runs on Neo4j today, which of its queries would carry over to Amazon Neptune Database, which need a rewrite, and which are blocked?**

It runs the same 18 questions on Neo4j (Cypher), on Neo4j with Neptune-ready openCypher text, on Apache TinkerPop Gremlin Server (the Gremlin dialect Neptune speaks), and optionally on a local Neptune emulation (Floci) that you reach through the real Neptune management API. Every answer goes through the same deny-by-default access check, driven by Keycloak tokens, and must cite only documents the caller may read.

Everything runs on your laptop with Docker. All data is synthetic.

## What you get

- **Pluggable backends behind small ports.** `neo4j` (Cypher baseline), `neo4j-opencypher` (Neptune-ready text), `gremlin` (TinkerPop 3.8.1, the line Neptune 1.5 supports), `neptune-local` (Floci Neptune emulation, opt-in) and `memory` (a pure-Python reference backend). Run `make backends` to list them.
- **An openCypher checker.** 15 rules (NEP001 to NEP015), each linked to the AWS page that documents the limit. It sorts each question into portable, rewrite or blocked, for a chosen Neptune engine version.
- **Deny-by-default authorization in the app layer.** Keycloak issues tokens with group claims. The app checks the signature, issuer, audience and expiry, works out the readable documents from the graph's own `Group -CAN_READ-> Document` edges, passes them into every query and filters every hop, then drops any answer whose citation points at a document the caller cannot read. Refusals all look the same.
- **Audit, logs and metrics.** A hash-chained JSONL audit log (IDs only, never text or tokens), JSON logs with secret redaction, and Prometheus metrics.
- **A parity report.** `results/parity-report.md` and `.json` compare every question, for every demo user, on every backend that can run it.
- **A hardened HTTP API.** `/livez` and `/readyz`, one JSON error shape, request IDs in every log line, per-user rate limiting, timeouts and retries, graceful shutdown, and a non-root, read-only container image ([ADR 0012](docs/adr/0012-api-runtime-hardening.md)).
- **Tests and CI.** Unit tests need no Docker. `make e2e` runs the whole flow on the real stack, for both profiles, locally and in GitHub Actions, with coverage gates.
- **Supply-chain checks.** gitleaks, pip-audit, dependency review, CodeQL, Trivy, CycloneDX SBOMs, OpenSSF Scorecard and Dependabot; every action pinned by SHA and every image by digest ([ADR 0011](docs/adr/0011-supply-chain-and-ci-gates.md), [scan findings](docs/security/scan-findings.md)).
- **Decision records** in [`docs/adr`](docs/adr) and a disabled **Terraform stub** for a later real-AWS check in [`infra/terraform`](infra/terraform).

## Quick start

You need Docker (with Compose v2), [uv](https://docs.astral.sh/uv/), GNU Make and Python 3.12 (uv can install it).

```bash
git clone https://github.com/santoshshinde2012/neptune-neo4j-parity-lab.git
cd neptune-neo4j-parity-lab
uv sync
make env           # writes .env with random local passwords (once; gitignored)
make up            # starts Neo4j, Gremlin Server and Keycloak, waits until healthy
make seed          # loads the synthetic graph into every enabled backend
make test          # unit and integration tests, with a coverage gate
make report        # writes results/parity-report.md and results/parity-report.json
make pivot         # retrieval-pivot leak probe: raw leaks vs. after the access layer
make audit-verify  # checks the audit log hash chain
make serve         # HTTP API on 127.0.0.1:8090; in a second terminal: make api-smoke
make down          # stops everything (keeps the Neo4j volume; make reset deletes it)
```

Or run the whole flow in one go, on a fresh stack, and stop it at the end (it first runs `make reset`, which deletes this lab's Docker volumes, because a Neo4j volume keeps the password it was created with):

```bash
make e2e                       # default stack
make e2e PROFILE=neptune-local # adds the Floci Neptune emulator
```

### Local Neptune emulation (optional)

```bash
make up PROFILE=neptune-local      # also builds the Gremlin image, starts Floci and creates a Neptune cluster
make seed PROFILE=neptune-local
make test PROFILE=neptune-local    # adds the neptune-local contract and integration tests
make report PROFILE=neptune-local  # writes results/parity-report-neptune-local.{md,json}
make pivot PROFILE=neptune-local   # the pivot probe on four backends
make down                          # deletes the cluster and stops everything
```

Floci needs the Docker socket and uses host ports 8182 to 8184 plus 24566. What it emulates, what it does not, and how it compares with LocalStack and graph-notebook: [docs/local-neptune-options.md](docs/local-neptune-options.md).

### The API as a container

```bash
make api-up                                          # builds the image, starts the stack and the API once its dependencies are healthy
make seed
make api-smoke API_URL=http://127.0.0.1:28090        # allowed user, user with no groups, no token
make api-down
```

The image runs as user 10001 on a read-only file system, and its health check calls `/livez`. Compose marks the service healthy only when `/readyz` passes.

Other targets: `make check` (checker only, no Docker), `make unit`, `make lint`, `make config` (settings, secrets masked), `make audit-deps`, `make secrets-scan`, `make scan-images`, `make sbom`, `make pre-commit`, `make reset`. Run `make help` for the list. If something goes wrong, see the [runbook](docs/runbook.md).

Ask one question as a demo user:

```bash
uv run parity ask --user carol --question Q04 --backend gremlin
uv run parity ask --user alice --question Q14 --backend neo4j-opencypher --param field=region
```

The local ports (all bound to 127.0.0.1) are Neo4j 27474 and 27687, Gremlin Server 28182, Keycloak 28080, and the API on 8090 (host) or 28090 (container). Change them in `.env`.

## Architecture

The API runs on the host (`make serve`) or as a container in the compose `api` profile (`make api-up`). Both use the same composition root.

```mermaid
flowchart LR
  U[Demo user] -->|password grant, dev only| KC[Keycloak realm parity]
  KC -->|RS256 access token with groups| ENTRY
  subgraph ENTRY[Entry points]
    CLI[parity CLI] --> BOOT[bootstrap: composition root]
    API[FastAPI: /ask, /livez, /readyz, /metrics] --> BOOT
  end
  API -. readyz probes .-> REG
  API -. JWKS .-> KC
  MW[Request ID, error envelope, rate limit] --> API
  subgraph CORE[Core, depends only on ports]
    S[AskService] --> AZ[DocumentAuthorizer]
    S --> OBS[[AskObserver port]]
    S --> RG[[ReadableGraph port]]
    PR[Parity runner] --> S
    PR --> SINK[[ReportSink port]]
    C[openCypher checker]
  end
  BOOT --> REG[Backend registry, entry points]
  BOOT --> S
  OBS --> TEL[Telemetry: audit chain, metrics, JSON logs]
  REG --> N1[(neo4j: Cypher)]
  REG --> N2[(neo4j-opencypher)]
  REG --> G[(gremlin: Gremlin Server 3.8.1)]
  REG --> NL[(neptune-local: Floci, Neptune API + SigV4)]
  REG --> MEM[(memory: reference)]
  RG -.implemented by.-> N1 & N2 & G & NL & MEM
```

## The question set

| ID | Question | Class on Neptune 1.5 | Why |
| --- | --- | --- | --- |
| Q01 | Which documents can I open? | portable | |
| Q02 | Who supplies a part? | portable | |
| Q03 | Which parts does a vendor supply? | portable | |
| Q04 | What is a vendor's risk rating? | portable | |
| Q05 | Which parts of a product come from a high-risk vendor? | portable | access checked on every hop |
| Q06 | What is within two readable hops of an entity? | portable | |
| Q07 | How many passages does each readable document have? | portable | |
| Q08 | Which vendors have no high risk rating in what I can read? | portable | |
| Q09 | Which parts have a readable supplier? | rewrite | COLLECT and EXISTS subqueries |
| Q10 | Which vendors and parts appear in readable supply facts? | rewrite | CALL subquery with a scope clause and UNION |
| Q11 | What is the shortest readable chain between two entities? | blocked | shortestPath (Gremlin can do it) |
| Q12 | Which readable documents mention a keyword? | rewrite | Neo4j `SEARCH` clause on a full-text index (NEP015) |
| Q13 | Which readable passages are closest to a query vector? | blocked | vector index procedure |
| Q14 | Show a document field chosen at run time | rewrite | dynamic property access |
| Q15 | Which readable documents were reviewed since a date? | rewrite | temporal types |
| Q16 | Which readable documents were reviewed most recently? | rewrite | computed LIMIT |
| Q17 | Which entities share a community with an entity? | portable | |
| Q18 | Which facts link out from entities in readable passages that mention a keyword? | portable | retrieval pivot, access checked on the hop |

The demo realm has seven made-up users: alice (procurement), bob (risk), carol (legal), dave (finance), erin (procurement and risk), frank (procurement and finance) and gina (no groups, so every question is refused).

## Results

The proof of concept was run end to end on a Mac on 2026-12-06 with `make e2e`, once with the default stack and once with `PROFILE=neptune-local`. Full write-up, method and phase-2 plan: [docs/results.md](docs/results.md).

| Measure | Default profile | `PROFILE=neptune-local` |
| --- | ---: | ---: |
| Portable / rewrite / blocked on Neptune 1.5.0.1 | 10 / 6 / 2 | 10 / 6 / 2 |
| Cases that matched the Neo4j baseline | 161 of 161 | 280 of 280 |
| By backend | `gremlin` 119/119, `neo4j-opencypher` 42/42 | `gremlin` 119/119, `neptune-local` 119/119, `neo4j-opencypher` 42/42 |
| Refusal cases compared | 42 | 78 |
| Tests | 151 unit; 207 passed, 15 skipped in total | 151 unit; 222 passed in total |
| Coverage (`make test`, gate 88%) | 89.41% | 89.55% |
| Retrieval pivot: raw rows citing a denied document | 24 | 32 |
| Retrieval pivot: denied citations after the access layer | 0 | 0 |
| Audit chain | intact | intact |

See [`results/parity-report.md`](results/parity-report.md) and [`results/parity-report-neptune-local.md`](results/parity-report-neptune-local.md) for the full matrices, and `results/pivot-probe*.json` for the pivot probe.

**Parity report and the retrieval-pivot probe** (default profile):

![make seed and make report output](docs/images/terminal-parity-report.gif)

![make pivot output: raw leaks found, none left after the access layer](docs/images/terminal-pivot-probe.gif)

**Allowed vs denied user on the HTTP API.** `make api-smoke` checks `/readyz`, then alice gets cited answers, gina (no groups) is refused, and a call with no token gets HTTP 401:

![make api-smoke: alice answered, gina refused, no token 401](docs/images/api-ask-allowed-vs-denied.gif)

**The retrieval pivot in Neo4j Browser.** Passage D-001-P1 mentions Sensor-Y and Orion Ltd; the hops out of them reach supply, rating and part facts, and each fact carries the document that supports it. A fact backed by a document the caller cannot read must be dropped, even though the caller may read the passage:

![Neo4j Browser showing the pivot paths out of passage D-001-P1](docs/images/neo4j-browser-pivot-path.png)

**Local Neptune emulation (Floci) run:**

![make up, seed, test, report and pivot with PROFILE=neptune-local](docs/images/neptune-local-floci-run.gif)

More snapshots (test run, audit check, metrics, the whole seeded graph) are listed in [docs/results.md](docs/results.md#snapshots). The terminal pictures are real terminal recordings made with [VHS](https://github.com/charmbracelet/vhs): each tape in [`docs/tapes/`](docs/tapes/) types and runs the real commands against the running stack, and you can re-record them with `vhs docs/tapes/<name>.tape`. The Neo4j Browser pictures are real browser screenshots taken with headless Chromium ([`scripts/snapshots/neo4j-browser.js`](scripts/snapshots/neo4j-browser.js)). No tokens or passwords appear in them.

## Docs

- [Results](docs/results.md): numbers, method, snapshots and the phase-2 plan
- [Threat model](docs/threat-model.md): STRIDE for the access layer and the retrieval pivot
- [Runbook](docs/runbook.md): health endpoints and troubleshooting
- [Best-practices audit](docs/best-practices-audit.md): what was checked, fixed and deferred
- [Scan findings](docs/security/scan-findings.md): Trivy, pip-audit and gitleaks results
- [Local Neptune options](docs/local-neptune-options.md) and the [decision records](docs/adr)

## Design: SOLID in practice

| Principle | Where it shows |
| --- | --- |
| Single responsibility | `authorization` (deny-by-default policy), `params` (parameter rules), `telemetry` (audit, metrics, logs), `service` (orchestration only), `parity` (report data), `report` (rendering and storage), one module per backend. |
| Open/closed | Backends are discovered from the `parity_lab.backends` entry point group. Adding `neptune-local` needed a new module and one line in `pyproject.toml`, and no change to the service, parity runner, CLI or API. Engine-specific query forms live with their backend, not in the question model. |
| Liskov substitution | One contract suite in `tests/contract/` runs against every backend (`memory` offline; `neo4j`, `neo4j-opencypher`, `gremlin` and `neptune-local` live). It checks the graph ACL, `QueryNotAvailable` for unsupported questions, and that every row cites only the documents passed in, on every hop. |
| Interface segregation | `ports.py` splits graph query, document access, loading, closing, audit, ask observation, token verification and report storage into separate small protocols. The ask path depends on query plus access only. |
| Dependency inversion | The core imports ports, never adapters. `bootstrap.build_container` is the single composition root; the CLI and API use it, and tests pass fakes. |

See [ADR 0007](docs/adr/0007-ports-adapters-and-backend-registry.md).

## What this lab does not prove

Local results are Neptune-shaped, not Neptune. The Gremlin backend is TinkerPop Gremlin Server with TinkerGraph, and the Neptune-ready openCypher text runs on Neo4j. The checker encodes documented Neptune limits but cannot prove a query runs on Neptune, and no timing here is a Neptune benchmark. Neptune Analytics is out of scope. The optional Floci emulation adds the Neptune management API and request signing, but it does not check signatures, serve TLS, the Neptune data API or openCypher over HTTPS. A short check against a real Neptune cluster is planned as phase 2 (see `infra/terraform`).

## Security notes

- No secrets live in the repo. `make env` writes `.env` (gitignored, mode 600) with random local passwords. See `.env.example` for the keys.
- The optional `neptune-local` profile mounts the Docker socket into Floci so it can start a container per cluster. Use it only on a development machine and run `make down` afterwards.
- The Keycloak password grant is turned on only for the local demo client, so tests can sign in without a browser. Do not use it for real users ([ADR 0006](docs/adr/0006-dev-only-password-grant.md)).
- Report security issues as described in [SECURITY.md](SECURITY.md).

## Contributing

Issues and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).

## Support

If this lab saved you some time, you can support the work here:

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-yellow?logo=buymeacoffee)](https://buymeacoffee.com/santoshshin)

## License

[MIT](LICENSE) © 2026 Santosh Shinde. Neo4j, Amazon Neptune, Apache TinkerPop and Keycloak are trademarks of their owners. This project is not affiliated with them.
