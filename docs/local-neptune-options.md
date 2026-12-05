# Running Neptune locally: what works on a laptop

There is no local or container edition of Amazon Neptune. Everything below is an emulation or a stand-in. This page records what each option gives you, what it does not, and what it costs. Everything here was tried on an Apple M1 Pro (arm64, 16 GB RAM, Docker Desktop with 10 CPUs and 7.6 GiB of memory) in December 2026.

## Summary

| Option | Started here? | Gremlin over WebSocket | openCypher over HTTPS | Neptune management API (boto3 `neptune`) | Neptune data API (boto3 `neptunedata`) | IAM (SigV4) checked | Engine underneath | Cost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TinkerPop Gremlin Server 3.8.1 (`gremlin` backend) | Yes | Yes, `ws://` (no TLS) | No | No | No | No | TinkerGraph, in memory | Free (Apache 2.0) |
| Floci 2.6.0, Neptune with `db-type=gremlin` (`neptune-local` backend) | Yes | Yes, `ws://` through Floci's proxy (no TLS) | No | Yes: create, describe, modify, delete clusters and instances, tags | No (`/status`, `/openCypher` and HTTP `/gremlin` do not answer) | No: signed headers pass through unchecked | Any Gremlin Server image; we use our 3.8.1 TinkerGraph image | Free (MIT) |
| Floci 2.6.0, Neptune with `db-type=neo4j` | Yes | No | No: openCypher over **Bolt**, with Neo4j's full Cypher (Neptune's limits are not enforced) | Yes | No | No | Neo4j (we used 2026.10.2) | Free (MIT) |
| Neptune graph-notebook 5.3.0 pointed at the local endpoint | Yes (client only, no Jupyter UI started) | `%%gremlin` works against both Gremlin Server and Floci | `%%oc` does not: it needs Neptune's HTTPS endpoint | n/a | `%status` hangs: no `/status` endpoint | n/a | n/a | Free (Apache 2.0) |
| LocalStack Neptune | Not tried: needs a paid plan, and no LocalStack token is set up on this machine | Yes, `ws://` | Not documented | Yes (56 of 70 operations) | Not documented | Yes, with `LOCALSTACK_ENFORCE_IAM=1` (Gremlin actions, engine 1.3.2.0 and later) | Gremlin Server, TinkerPop up to 3.7.2 (engines up to 1.4.3.0) | Ultimate plan, about $89 per license per month billed annually (Neptune is not in Hobby or Base) |

**Pick:** Floci with `db-type=gremlin` is the best free option. It is the only free one that lets an app find its cluster through the real Neptune management API, as it would on AWS, and it runs the same TinkerPop 3.8.1 line that Neptune 1.5 supports. The lab wires it in as the `neptune-local` backend (`make up PROFILE=neptune-local`).

## Results on this machine

`make report PROFILE=neptune-local` ran all 18 questions for all 7 demo users with real Keycloak tokens (2026-12-05):

| Backend | Matched the Neo4j baseline | Average query time (local, not a benchmark) |
| --- | ---: | ---: |
| `gremlin` (Gremlin Server) | 119 of 119 | 2.5 ms |
| `neptune-local` (Floci) | 119 of 119 | 4.2 ms |
| `neo4j-opencypher` (rewrites only) | 42 of 42 | 4.2 ms |

`neptune-local` and `gremlin` gave the same answers for every case, which is expected: both run TinkerGraph and the same Gremlin traversals. What `neptune-local` adds is the AWS-shaped path around the data: cluster discovery through `DescribeDBClusters`, an engine version on the cluster, and a SigV4-signed WebSocket handshake. That is the code path a real Neptune check (phase 2) needs.

Memory use while idle, from `docker stats`: Floci itself about 60 to 90 MiB, and the Gremlin Server it starts for the cluster about 310 to 410 MiB. Floci started in under a second; a new cluster was ready in about 25 seconds (most of it Gremlin Server start-up).

## Fidelity gaps (all local options)

- **No TLS.** Neptune only accepts `wss://` and `https://`. Locally everything is plain `ws://`.
- **No openCypher endpoint.** Neptune serves openCypher over HTTPS (`/openCypher`) and Bolt. No free option emulates it. Floci's `neo4j` mode is plain Neo4j, so it accepts Cypher that Neptune rejects (for example `shortestPath`). The lab covers openCypher with the static checker plus the `neo4j-opencypher` backend instead.
- **No data API.** `neptunedata` calls (engine status, query status, bulk loader, openCypher and Gremlin over HTTP) are not served by Floci or Gremlin Server.
- **IAM is not enforced** on Floci or Gremlin Server. The `neptune-local` backend signs the handshake anyway, so the signing code is exercised; an integration test shows an unsigned connection also works there, which real Neptune with IAM auth would refuse.
- **Engine behavior.** TinkerGraph is not Neptune's storage engine. Query plans, transaction semantics, `evaluationTimeout` handling, limits on result size and request size, and performance all differ. Neptune-specific Gremlin extensions and query hints are not available.
- **Floci's spawned containers** are started by Floci, not by our compose file, so our hardening (dropped capabilities, memory limits) does not apply to them, and Floci needs the Docker socket. Keep the profile on a development machine and run `make down` when you are done.

## Floci: project check

- Repository: https://github.com/floci-io/floci, MIT license, about 32,000 stars, commits and releases every few weeks (2.6.0 on Nov 30, 2026). Neptune support landed in May 2026 and has had steady fixes since.
- Neptune service docs: https://floci.io/floci/services/neptune/
- Underneath: Floci starts one container per Neptune cluster, `tinkerpop/gremlin-server` by default (3.7.3) or Neo4j when `FLOCI_SERVICES_NEPTUNE_DB_TYPE=neo4j`, and relays a host port (8182 to 8282) to it. The lab points `FLOCI_SERVICES_NEPTUNE_DEFAULT_IMAGE` at `parity-lab/neptune-gremlin:3.8.1`, a two-line image on top of the pinned Gremlin Server 3.8.1 with string IDs (see `deploy/floci/`).

## LocalStack: what it would add

LocalStack documents Neptune with Gremlin only, engine versions up to 1.4.3.0 (TinkerPop 3.7.2), and IAM enforcement for Gremlin queries. That last point is the one real gain over Floci, but the engine line is older than the 1.5 / TinkerPop 3.8 line this lab targets, and it needs the Ultimate plan (or a verified student plan). To try it later: put a LocalStack auth token in your shell (never in this repo), start LocalStack with `LOCALSTACK_ENFORCE_IAM=1`, and point `PARITY_FLOCI_URL` at its endpoint; the `neptune-local` backend uses only standard `neptune` API calls. This was not tried.

## Pointing graph-notebook at the local endpoint

```bash
uv run --no-project --python 3.11 --with graph-notebook jupyter notebook   # in a scratch folder
```

Then in a notebook cell (the client calls were tested here; the notebook UI itself was not opened):

```
%%graph_notebook_config
{"host": "localhost", "port": 8182, "ssl": false, "auth_mode": "DEFAULT", "aws_region": "us-east-1"}
```

Use port 8182 for Floci (`make up PROFILE=neptune-local`) or 28182 for the plain Gremlin Server. `%%gremlin` cells work. `%status`, `%%oc` and the loader magics need Neptune's HTTPS endpoints and do not work locally.
