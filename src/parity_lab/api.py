"""A small HTTP API: the same questions, for callers with a Keycloak access token.

The app depends on `ApiDeps` (a service, a token verifier, settings and a close hook), built by a factory the caller
passes in. In production that factory is `bootstrap.build_container`; tests pass fakes.

Runtime behavior (see docs/adr/0012-api-runtime-hardening.md):

- `/livez` says the process is up. `/readyz` checks every enabled backend and the Keycloak signing keys, and answers
  503 until they respond. `/health` is kept as an alias of `/livez`.
- Every response carries an `X-Request-ID` (the caller's, if it is short and plain, or a new one). The same ID is
  added to every log line written while the request runs.
- Errors share one JSON shape: `{"error": {"code", "message", "request_id"}}`. Unexpected errors never echo
  internals.
- `POST /ask` has a per-subject token bucket (`PARITY_RATE_LIMIT_PER_MINUTE`, 0 turns it off) and answers 429 with
  `Retry-After` when it is empty.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import asynccontextmanager
from typing import Annotated, Any, Protocol

import httpx
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from parity_lab import __version__
from parity_lab.auth import AuthError, Principal
from parity_lab.checker import classify
from parity_lab.config import Settings
from parity_lab.context import current_request_id, new_request_id, reset_request_id, set_request_id
from parity_lab.metrics import DENIALS, HTTP_REQUESTS, REGISTRY
from parity_lab.params import InvalidParams
from parity_lab.ports import BackendError, QueryNotAvailable, TokenVerifierPort
from parity_lab.questions import QUESTIONS
from parity_lab.resilience import RateLimiter
from parity_lab.service import AskService, UnknownBackend, UnknownQuestion

log = logging.getLogger("parity_lab.api")
_READINESS_GROUP = "__readiness_probe__"
_ERROR_CODES = {
    400: "bad_request",
    401: "unauthorized",
    404: "not_found",
    405: "method_not_allowed",
    422: "invalid_request",
    429: "rate_limited",
    500: "internal_error",
    503: "backend_unavailable",
}


class ApiDeps(Protocol):
    settings: Settings
    service: AskService

    @property
    def verifier(self) -> TokenVerifierPort: ...

    def close(self) -> None: ...


class AskRequest(BaseModel):
    question_id: str = Field(max_length=16)
    backend: str = Field(default="neo4j", max_length=32)
    params: dict[str, str | int] = Field(default_factory=dict)


def error_body(status: int, message: str) -> dict[str, Any]:
    return {
        "error": {"code": _ERROR_CODES.get(status, "error"), "message": message, "request_id": current_request_id()}
    }


def _check_backends(service: AskService, timeout: float) -> dict[str, str]:
    """Ask each backend a real, cheap read that returns nothing. Runs in worker threads with a deadline."""
    results: dict[str, str] = {}
    pool = ThreadPoolExecutor(max_workers=max(1, len(service.backends)))
    try:
        futures = {
            name: pool.submit(service.backend(name).readable_documents, [_READINESS_GROUP]) for name in service.backends
        }
        for name, future in futures.items():
            try:
                future.result(timeout=timeout)
                results[name] = "ok"
            except FutureTimeout:
                results[name] = "timeout"
            except Exception as exc:
                results[name] = f"error: {type(exc).__name__}"
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return results


def _check_keycloak(settings: Settings, timeout: float) -> str:
    try:
        httpx.get(settings.jwks_url, timeout=timeout).raise_for_status()
    except httpx.HTTPError as exc:
        return f"error: {type(exc).__name__}"
    return "ok"


def create_app(
    deps_factory: Callable[[], ApiDeps],
    *,
    keycloak_check: Callable[[Settings, float], str] = _check_keycloak,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        deps = deps_factory()
        app.state.deps = deps
        app.state.limiter = RateLimiter(deps.settings.rate_limit_per_minute)
        log.info("api started", extra={"version": __version__, "backends": deps.service.backends})
        yield
        # Graceful shutdown: uvicorn stops accepting connections and drains in-flight requests first. The Gremlin
        # driver runs its own event loop, so close the backends off the server loop.
        log.info("api stopping")
        await asyncio.to_thread(app.state.deps.close)

    app = FastAPI(title="Neptune vs Neo4j parity lab", version=__version__, lifespan=lifespan)

    @app.middleware("http")
    async def request_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        rid = new_request_id(request.headers.get("x-request-id"))
        token = set_request_id(rid)
        try:
            try:
                response = await call_next(request)
            except Exception:
                log.exception("unhandled error", extra={"path": request.url.path})
                response = JSONResponse(error_body(500, "internal error"), status_code=500)
            route = request.scope.get("route")
            HTTP_REQUESTS.labels(getattr(route, "path", "unmatched"), str(response.status_code)).inc()
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            reset_request_id(token)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(error_body(exc.status_code, str(exc.detail)), exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(str(p) for p in e.get("loc", ())[1:]) or "body" for e in exc.errors()})
        return JSONResponse(error_body(422, f"invalid request: {', '.join(fields)}"), 422)

    def deps(request: Request) -> ApiDeps:
        value: ApiDeps = request.app.state.deps
        return value

    def principal_from(request: Request, authorization: str | None) -> Principal:
        token = None
        if authorization and authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
        d = deps(request)
        try:
            return d.verifier.verify(token)
        except AuthError:
            d.service.observer.token_rejected(request.url.path)
            raise HTTPException(
                status_code=401, detail="a valid bearer token is required", headers={"WWW-Authenticate": "Bearer"}
            ) from None

    @app.get("/livez")
    @app.get("/health")
    def livez() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz(request: Request) -> JSONResponse:
        d = deps(request)
        timeout = d.settings.connect_timeout_seconds
        backends, keycloak = await asyncio.gather(
            asyncio.to_thread(_check_backends, d.service, timeout),
            asyncio.to_thread(keycloak_check, d.settings, timeout),
        )
        ready = keycloak == "ok" and all(v == "ok" for v in backends.values())
        body = {"status": "ready" if ready else "not_ready", "backends": backends, "keycloak": keycloak}
        return JSONResponse(body, status_code=200 if ready else 503)

    @app.get("/metrics")
    def metrics() -> PlainTextResponse:
        return PlainTextResponse(generate_latest(REGISTRY).decode(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/questions")
    def questions(request: Request) -> list[dict[str, str]]:
        engine = deps(request).settings.target_engine
        return [{"id": q.id, "title": q.title, "classification": classify(q, engine).kind} for q in QUESTIONS.values()]

    @app.post("/ask")
    def ask(
        body: AskRequest, request: Request, authorization: Annotated[str | None, Header()] = None
    ) -> dict[str, Any]:
        principal = principal_from(request, authorization)
        limiter: RateLimiter = request.app.state.limiter
        if not limiter.allow(principal.subject):
            DENIALS.labels("rate_limited").inc()
            raise HTTPException(status_code=429, detail="too many requests", headers={"Retry-After": "1"})
        try:
            return deps(request).service.ask(principal, body.question_id, body.backend, body.params).to_dict()
        except (UnknownQuestion, UnknownBackend) as exc:
            raise HTTPException(status_code=404, detail=f"unknown {exc}") from None
        except (InvalidParams, QueryNotAvailable) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        except BackendError:
            # Log the registered name, never the caller's text (CodeQL py/log-injection).
            name = next((b for b in deps(request).service.backends if b == body.backend), "unknown")
            log.warning("backend unavailable", extra={"backend": name})
            raise HTTPException(status_code=503, detail="graph backend unavailable") from None

    return app
