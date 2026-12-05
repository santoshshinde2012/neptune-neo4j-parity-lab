"""A small HTTP API: the same questions, for callers with a Keycloak access token.

The app depends on `ApiDeps` (a service, a token verifier, settings and a close hook), built by a factory the caller
passes in. In production that factory is `bootstrap.build_container`; tests pass fakes.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any, Protocol

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from parity_lab import __version__
from parity_lab.auth import AuthError, Principal
from parity_lab.checker import classify
from parity_lab.config import Settings
from parity_lab.metrics import REGISTRY
from parity_lab.params import InvalidParams
from parity_lab.ports import BackendError, QueryNotAvailable, TokenVerifierPort
from parity_lab.questions import QUESTIONS
from parity_lab.service import AskService, UnknownBackend, UnknownQuestion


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


def create_app(deps_factory: Callable[[], ApiDeps]) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.deps = deps_factory()
        yield
        # The Gremlin driver runs its own event loop, so close the backends off the server loop.
        await asyncio.to_thread(app.state.deps.close)

    app = FastAPI(title="Neptune vs Neo4j parity lab", version=__version__, lifespan=lifespan)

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

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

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
        try:
            return deps(request).service.ask(principal, body.question_id, body.backend, body.params).to_dict()
        except (UnknownQuestion, UnknownBackend) as exc:
            raise HTTPException(status_code=404, detail=f"unknown {exc}") from None
        except (InvalidParams, QueryNotAvailable) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        except BackendError:
            raise HTTPException(status_code=503, detail="graph backend unavailable") from None

    return app
