from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from parity_lab.api import create_app
from parity_lab.audit import AuditLog
from parity_lab.auth import AuthError, Principal
from parity_lab.config import Settings
from parity_lab.model import Row
from parity_lab.service import AskService
from tests.conftest import FakeAdapter, make_service


@dataclass
class Deps:
    settings: Settings
    service: AskService
    verifier: StaticVerifier
    closed: bool = False

    def close(self) -> None:
        self.closed = True


class StaticVerifier:
    def verify(self, token: str | None) -> Principal:
        if token == "alice":
            return Principal("sub-a", "alice", ("procurement",))
        raise AuthError("invalid token")


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    adapter = FakeAdapter("neo4j", {"procurement": {"D-001"}}, [Row("Orion Ltd", ("D-001-P1",))])
    service = make_service({"neo4j": adapter}, AuditLog(tmp_path / "audit.jsonl"))
    deps = Deps(Settings(_env_file=None), service, StaticVerifier())  # type: ignore[call-arg]
    with TestClient(create_app(lambda: deps)) as c:
        yield c  # type: ignore[misc]
    assert deps.closed


def test_health_questions_metrics(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    questions = client.get("/questions").json()
    assert len(questions) == 18
    assert {q["classification"] for q in questions} == {"portable", "rewrite", "blocked"}
    assert "parity_asks_total" in client.get("/metrics").text


def test_ask_requires_token(client: TestClient) -> None:
    for headers in ({}, {"Authorization": "Bearer nope"}, {"Authorization": "Basic alice"}):
        r = client.post("/ask", json={"question_id": "Q02"}, headers=headers)
        assert r.status_code == 401
        assert r.headers["www-authenticate"] == "Bearer"


def test_ask_answers(client: TestClient) -> None:
    r = client.post("/ask", json={"question_id": "Q02"}, headers={"Authorization": "Bearer alice"})
    assert r.status_code == 200
    assert r.json()["answers"] == [{"answer": "Orion Ltd", "citations": ["D-001-P1"]}]


def test_ask_errors(client: TestClient) -> None:
    auth = {"Authorization": "Bearer alice"}
    assert client.post("/ask", json={"question_id": "Q99"}, headers=auth).status_code == 404
    assert client.post("/ask", json={"question_id": "Q02", "backend": "x"}, headers=auth).status_code == 404
    bad = {"question_id": "Q02", "params": {"docs": "D-006"}}
    assert client.post("/ask", json=bad, headers=auth).status_code == 400
