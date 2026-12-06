# 0012. API runtime hardening

Date: 2026-12-06. Status: Accepted.

## Context

The HTTP API started as a thin demo: one `/health` route, FastAPI's default errors, no request IDs, no limits, and backends that failed on the first network error. It was also only run on the host. A team copying the lab would have to redo all of this before putting it behind a load balancer.

## Decision

- **Liveness and readiness are separate.** `/livez` (and the old `/health`) only says the process runs. `/readyz` runs a cheap read on every enabled backend and fetches Keycloak's signing keys, each with a deadline, and answers 503 with a per-check body if anything fails.
- **One error shape.** Every error is `{"error": {"code", "message", "request_id"}}` with a small set of codes (`bad_request`, `unauthorized`, `not_found`, `invalid_request`, `rate_limited`, `backend_unavailable`, `internal_error`). Unexpected errors log the stack trace and return a generic 500 that never echoes input or internals.
- **Request IDs.** A middleware accepts a safe `X-Request-ID` or makes one, returns it on every response, and adds it to every JSON log line through a context variable.
- **Rate limiting.** A per-subject token bucket on `/ask` (`PARITY_RATE_LIMIT_PER_MINUTE`, default 120, 0 turns it off) returns 429 with `Retry-After` and counts `parity_denials_total{reason="rate_limited"}`. It is in-process, which is enough for one local process; a shared deployment should rate limit at the gateway.
- **Timeouts and retries.** Connect, acquisition and query timeouts on Neo4j; connect retries with exponential backoff and one reconnect on Gremlin and Neptune-local reads; transport retries on Keycloak. When retries run out, the API answers 503 `backend_unavailable`.
- **Fail-fast typed settings.** URL schemes, ranges and names are validated at start. A bad value stops the process with exit code 2 and a message that names the field but not the value. `parity config` prints the settings with secrets masked.
- **Graceful shutdown.** uvicorn drains for up to 10 seconds, then the API closes its backend connections and logs `api stopping`.
- **Container.** A multi-stage image built from the lock file, running as user 10001 on a read-only file system with a health check, plus a compose `api` profile that waits for its dependencies to be healthy.
- **No OpenTelemetry for now.** Prometheus metrics, JSON logs with request IDs and the audit chain cover what the lab needs to show. Tracing would add an SDK, an exporter and a collector to a local lab with one process and no fan-out. It is a good next step for a real service, and the request ID middleware is where a trace context would go.

## Consequences

- Orchestrators can tell "restart me" from "stop routing to me".
- Clients get stable error codes, and a support question can be traced by one ID.
- One noisy user cannot starve the others in a single process, but the limit is not shared across replicas.
- Short backend outages are absorbed; long ones fail fast with a clear 503 instead of hanging.
