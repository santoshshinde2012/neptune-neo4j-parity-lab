#!/usr/bin/env bash
# End-to-end run of the lab, the same steps the README quick start lists, on a fresh stack.
#   make e2e                       default stack (Neo4j, Gremlin Server, Keycloak)
#   make e2e PROFILE=neptune-local adds the Floci Neptune emulator and the neptune-local backend
# It starts with `make reset`, which deletes this lab's Docker volumes: a Neo4j volume keeps the password it was
# created with, so a volume left by another clone would fail the health check. The data is synthetic.
# Set E2E_KEEP_UP=1 to leave the stack running at the end.
set -euo pipefail
cd "$(dirname "$0")/.."

PROFILE="${PROFILE:-}"
P=${PROFILE:+PROFILE=$PROFILE}
API_URL="http://127.0.0.1:${PARITY_API_PORT:-8090}"
SERVE_LOG="var/e2e-serve.log"
SERVE_PID=""

step() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }

cleanup() {
  local code=$?
  if [[ -n "$SERVE_PID" ]] && kill -0 "$SERVE_PID" 2>/dev/null; then
    kill -TERM "$SERVE_PID" 2>/dev/null || true
    wait "$SERVE_PID" 2>/dev/null || true
  fi
  if [[ "${E2E_KEEP_UP:-0}" != "1" ]]; then
    step "make down"
    make down >/dev/null 2>&1 || true
  fi
  if [[ $code -eq 0 ]]; then step "e2e passed${PROFILE:+ ($PROFILE)}"; else step "e2e FAILED (exit $code)"; fi
  exit $code
}
trap cleanup EXIT

step "make env";          make env
step "make reset (fresh volumes)"; make reset >/dev/null
step "make up $P";        make up $P
step "make seed $P";      make seed $P
step "make lint";         make lint
step "make test $P";      make test $P
step "make report $P";    make report $P
step "make pivot $P";     make pivot $P
step "make audit-verify"; make audit-verify

step "make serve (background) and wait for /readyz"
mkdir -p var
uv run parity serve >"$SERVE_LOG" 2>&1 &
SERVE_PID=$!
for _ in $(seq 1 60); do
  if curl -fsS "$API_URL/readyz" >/dev/null 2>&1; then break; fi
  kill -0 "$SERVE_PID" 2>/dev/null || { echo "serve exited; see $SERVE_LOG"; exit 1; }
  sleep 1
done
curl -fsS "$API_URL/readyz" >/dev/null

step "API smoke on neo4j"
uv run parity api-smoke --url "$API_URL"
if [[ "$PROFILE" == "neptune-local" ]]; then
  step "API smoke on neptune-local"
  uv run parity api-smoke --url "$API_URL" --backend neptune-local
fi

step "graceful shutdown of the API"
kill -TERM "$SERVE_PID"
wait "$SERVE_PID" || true
SERVE_PID=""
grep -q '"api stopping"' "$SERVE_LOG" && echo "API drained and closed its backends"
