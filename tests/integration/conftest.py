"""Integration fixtures. These tests need `make up` and `make seed`.

They skip when the stack is not reachable, unless PARITY_REQUIRE_STACK=1 (set in CI), where they fail instead.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from parity_lab.adapter.base import GraphAdapter
from parity_lab.audit import AuditLog
from parity_lab.auth import TokenVerifier
from parity_lab.config import Settings
from parity_lab.questions import QUESTIONS
from parity_lab.service import AskService
from parity_lab.wiring import build_adapters, close_all


@pytest.fixture(scope="session")
def settings() -> Settings:
    cfg = Settings()
    try:
        httpx.get(cfg.jwks_url, timeout=5).raise_for_status()
    except httpx.HTTPError as exc:
        if os.environ.get("PARITY_REQUIRE_STACK") == "1":
            pytest.fail(f"stack not reachable: {exc}")
        pytest.skip("stack not running; run make up && make seed")
    return cfg


@pytest.fixture(scope="session")
def adapters(settings: Settings) -> Iterator[dict[str, GraphAdapter]]:
    built = build_adapters(settings)
    yield built
    close_all(built)


@pytest.fixture
def service(adapters: dict[str, GraphAdapter], tmp_path: Path) -> AskService:
    return AskService(adapters, QUESTIONS, AuditLog(tmp_path / "audit.jsonl"))


@pytest.fixture(scope="session")
def verifier(settings: Settings) -> TokenVerifier:
    return TokenVerifier.from_settings(settings)
