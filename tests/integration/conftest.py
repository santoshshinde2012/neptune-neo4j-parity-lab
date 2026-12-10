"""Integration fixtures. These tests need `make up` and `make seed`.

They skip when the stack is not reachable, unless PARITY_REQUIRE_STACK=1 (set for a full local run),
where they fail instead.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from parity_lab.audit import AuditLog
from parity_lab.auth import TokenVerifier
from parity_lab.bootstrap import Container, build_container
from parity_lab.config import Settings
from parity_lab.ports import GraphBackend
from parity_lab.service import AskService
from tests.conftest import make_service


@pytest.fixture(scope="session")
def container(settings: Settings) -> Iterator[Container]:
    built = build_container(settings, backend_names=["neo4j", "neo4j-opencypher", "gremlin"])
    yield built
    built.close()


@pytest.fixture(scope="session")
def adapters(container: Container) -> dict[str, GraphBackend]:
    return container.backends


@pytest.fixture
def service(adapters: dict[str, GraphBackend], tmp_path: Path) -> AskService:
    return make_service(adapters, AuditLog(tmp_path / "audit.jsonl"))  # type: ignore[no-any-return]


@pytest.fixture(scope="session")
def verifier(settings: Settings) -> TokenVerifier:
    return TokenVerifier.from_settings(settings)
