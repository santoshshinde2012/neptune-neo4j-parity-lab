"""A small HTTP API: the same questions, for callers with a Keycloak access token."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from parity_lab.adapter.base import BackendError, QueryNotAvailable
from parity_lab.auth import AuthError, Principal, TokenVerifier
from parity_lab.checker import classify
from parity_lab.config import Settings
from parity_lab.metrics import DENIALS, REGISTRY
from parity_lab.questions import QUESTIONS
from parity_lab.service import AskService, InvalidParams, UnknownBackend, UnknownQuestion
from parity_lab.wiring import build_service, close_all


class AskRequest(BaseModel):
    question_id: str = Field(max_length=16)
    backend: str = Field(default="neo4j", max_length=32)
    params: dict[str, str | int] = Field(default_factory=dict)


def create_app(
    settings: Settings | None = None, service: AskService | None = None, verifier: TokenVerifier | None = None
) -> FastAPI:
    cfg = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned = service is None
        app.state.service = service or build_service(cfg)
        app.state.verifier = verifier or TokenVerifier.from_settings(cfg)
        yield
        if owned:
            # The Gremlin driver runs its own event loop, so close the adapters off the server loop.
            adapters = {b: app.state.service.adapter(b) for b in app.state.service.backends}
            await asyncio.to_thread(close_all, adapters)

    app = FastAPI(title="Neptune vs Neo4j parity lab", version="0.1.0", lifespan=lifespan)

    def principal_from(request: Request, authorization: str | None) -> Principal:
        token = None
        if authorization and authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
        try:
            principal: Principal = request.app.state.verifier.verify(token)
        except AuthError:
            DENIALS.labels("invalid_token").inc()
            request.app.state.service._audit.record("token_invalid", path=request.url.path)
            raise HTTPException(
                status_code=401, detail="a valid bearer token is required", headers={"WWW-Authenticate": "Bearer"}
            ) from None
        return principal

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics")
    def metrics() -> PlainTextResponse:
        return PlainTextResponse(generate_latest(REGISTRY).decode(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/questions")
    def questions() -> list[dict[str, str]]:
        return [
            {"id": q.id, "title": q.title, "classification": classify(q, cfg.target_engine).kind}
            for q in QUESTIONS.values()
        ]

    @app.post("/ask")
    def ask(
        body: AskRequest, request: Request, authorization: Annotated[str | None, Header()] = None
    ) -> dict[str, Any]:
        principal = principal_from(request, authorization)
        try:
            return request.app.state.service.ask(principal, body.question_id, body.backend, body.params).to_dict()  # type: ignore[no-any-return]
        except (UnknownQuestion, UnknownBackend) as exc:
            raise HTTPException(status_code=404, detail=f"unknown {exc}") from None
        except (InvalidParams, QueryNotAvailable) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        except BackendError:
            raise HTTPException(status_code=503, detail="graph backend unavailable") from None

    return app
