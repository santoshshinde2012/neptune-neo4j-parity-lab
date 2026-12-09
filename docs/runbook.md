# Runbook and troubleshooting

How to run, check and fix the lab on a laptop. Every command runs from the repository root.

## Daily use

| Task | Command |
| --- | --- |
| First setup | `uv sync && make env` |
| Start, load, check | `make up && make seed && make test` |
| Whole flow on a fresh stack (runs `make reset` first), then stop | `make e2e` or `make e2e PROFILE=neptune-local` |
| See the effective settings (secrets masked) | `make config` |
| API on the host | `make serve`, then `make api-smoke` in a second terminal |
| API as a container | `make api-up`, `make seed`, `make api-smoke API_URL=http://127.0.0.1:28090`, `make api-down` |
| Stop (keep data) / stop and wipe | `make down` / `make reset` |
| Security checks | `make audit-deps`, `make secrets-scan`, `make scan-images`, `make sbom` |

## Health endpoints

- `GET /livez` (alias `/health`) answers 200 while the process runs. Use it for liveness: restart only if this fails.
- `GET /readyz` answers 200 only when every enabled backend answers a probe query and Keycloak's JWKS is reachable, within the query timeout. Otherwise it answers 503 with a per-check body such as `{"status": "not_ready", "backends": {"neo4j": "ok", "gremlin": "timeout"}, "keycloak": "ok"}`. Use it for readiness: stop sending traffic, do not restart.
- `GET /metrics` is Prometheus text. Useful series: `parity_http_requests_total{route,code}`, `parity_denials_total{reason}`, `parity_query_seconds`, `parity_citations_blocked_total`.

Every response carries `X-Request-ID`. Send your own (8 to 64 characters of letters, digits, `.`, `_`, `-`) to follow one call through the logs; otherwise the API makes one.

## Troubleshooting

### Neo4j: "The client is unauthorized due to authentication failure"

The Neo4j volume keeps the password it was created with. If `.env` was written again (a new clone, or `rm .env && make env`), the new password no longer matches. Fix it by wiping the volume, which deletes the local graph (it is synthetic, so `make seed` brings it back):

```bash
make reset && make up && make seed
```

### A port is already in use

The lab binds only to 127.0.0.1: Neo4j 27474 and 27687, Gremlin Server 28182, Keycloak 28080, the API 8090 on the host or 28090 in the container, and Floci 24566 plus 8182 to 8184 for clusters. Change the port in `.env` (`NEO4J_HTTP_PORT`, `API_PORT` and so on) and run `make up` again. Find the owner with `lsof -nP -iTCP:<port> -sTCP:LISTEN`.

### `make up` waits and then fails on a health check

Run `docker compose ps` and `docker compose logs <service> --tail 50`. Keycloak needs the most time (about 30 to 60 seconds on a laptop). On low memory, give Docker at least 4 GB.

### `/readyz` returns 503

Look at the `backends` and `keycloak` fields. `timeout` for a backend means it did not answer the probe within `PARITY_QUERY_TIMEOUT_SECONDS`, and `error: <type>` means the probe failed; check the container with `docker compose ps`. A Keycloak error in the API container usually means `PARITY_KEYCLOAK_INTERNAL_URL` is wrong; it must point at `http://keycloak:8080` inside the compose network, while `PARITY_KEYCLOAK_URL` stays the public issuer URL.

### HTTP 429 `rate_limited`

One subject made more than `PARITY_RATE_LIMIT_PER_MINUTE` calls (default 120) in a minute. Wait for `Retry-After` seconds, or raise the limit. `0` turns the limit off (only for load tests).

### HTTP 503 `backend_unavailable`

The backend stayed unreachable after `PARITY_RETRY_ATTEMPTS` tries with exponential backoff from `PARITY_RETRY_BASE_DELAY_SECONDS`. Bring the backend back (`make up`); the API reconnects on the next call.

### A settings error at start: `PARITY_<FIELD>: ...`, exit code 2

A value in `.env` or the environment failed validation (for example a `neo4j_uri` that is not `bolt://` or `neo4j://`). The message names the field and never prints the value. Fix it and run again; `make config` shows what the app sees.

### neptune-local: no cluster, or Gremlin on 8182 refuses

`make up PROFILE=neptune-local` builds the Gremlin image Floci starts per cluster, starts Floci and creates the cluster. If a run was interrupted, `make down` deletes the cluster container too; then start again. Floci needs the Docker socket, so it does not work on hosts that do not expose one.

### The audit check fails

`make audit-verify` reports the first entry whose hash does not match. The log is append-only on purpose. For a local lab, move `var/audit/audit.jsonl` aside and start a new chain; never edit entries by hand.

### Pre-commit or `make secrets-scan` fails on gitleaks

Do not commit `.env` or any token. If the finding is a test fixture, use an obviously fake value and, if needed, a `gitleaks:allow` comment on that line with a reason in the PR.

## Re-recording the pictures

- Terminal recordings: `brew install vhs`, start the stack, then `vhs docs/tapes/<name>.tape`. Each tape runs the real commands and writes a GIF and a PNG into `docs/images/`.
- Neo4j Browser screenshots: `scripts/snapshots/neo4j-browser.js` (see the header of the file for the options).
