"""Runtime behavior of the HTTP API: liveness vs readiness, request IDs, error shape and rate limiting."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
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


class Verifier:
    def verify(self, token: str | None) -> Principal:
        if token in {"alice", "bob"}:
            return Principal(f"sub-{token}", token, ("procurement",))
        raise AuthError("invalid token")


@dataclass
class Deps:
    settings: Settings
    service: AskService
    verifier: Verifier

    def close(self) -> None:
        pass


class BrokenAdapter(FakeAdapter):
    def readable_documents(self, groups: Sequence[str]) -> set[str]:
        raise ConnectionError("down")


def _client(tmp_path: Path, *, rate: int = 0, broken: bool = False, keycloak: str = "ok") -> Iterator[TestClient]:
    cls = BrokenAdapter if broken else FakeAdapter
    adapter = cls("neo4j", {"procurement": {"D-001"}}, [Row("Orion Ltd", ("D-001-P1",))])
    service = make_service({"neo4j": adapter}, AuditLog(tmp_path / "audit.jsonl"))
    settings = Settings(_env_file=None, rate_limit_per_minute=rate, connect_timeout_seconds=1)  # type: ignore[call-arg]
    app = create_app(lambda: Deps(settings, service, Verifier()), keycloak_check=lambda s, t: keycloak)
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    yield from _client(tmp_path)


def test_liveness_and_health_alias(client: TestClient) -> None:
    assert client.get("/livez").json() == {"status": "ok"}
    assert client.get("/health").json() == {"status": "ok"}


def test_readiness_ok(client: TestClient) -> None:
    r = client.get("/readyz")
    assert r.status_code == 200
    assert r.json() == {"status": "ready", "backends": {"neo4j": "ok"}, "keycloak": "ok"}


def test_readiness_fails_when_a_backend_or_keycloak_is_down(tmp_path: Path) -> None:
    for c in _client(tmp_path, broken=True):
        r = c.get("/readyz")
        assert r.status_code == 503
        assert r.json()["backends"] == {"neo4j": "error: ConnectionError"}
    for c in _client(tmp_path, keycloak="error: ConnectError"):
        assert c.get("/readyz").status_code == 503


def test_request_id_is_generated_or_reused(client: TestClient) -> None:
    generated = client.get("/livez").headers["x-request-id"]
    assert len(generated) == 32
    assert client.get("/livez", headers={"X-Request-ID": "trace-12345678"}).headers["x-request-id"] == "trace-12345678"
    # Anything unusual is replaced, so log lines cannot be forged through the header.
    assert client.get("/livez", headers={"X-Request-ID": "bad id\nx"}).headers["x-request-id"] != "bad id\nx"


def test_errors_share_one_shape(client: TestClient) -> None:
    r = client.post("/ask", json={"question_id": "Q02"}, headers={"X-Request-ID": "req-abcdefgh"})
    assert r.status_code == 401
    assert r.json() == {
        "error": {"code": "unauthorized", "message": "a valid bearer token is required", "request_id": "req-abcdefgh"}
    }
    r = client.post("/ask", json={"backend": "neo4j"}, headers={"Authorization": "Bearer alice"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"
    assert "question_id" in r.json()["error"]["message"]
    assert client.get("/nope").json()["error"]["code"] == "not_found"


def test_rate_limit_per_subject(tmp_path: Path) -> None:
    for c in _client(tmp_path, rate=2):
        alice = {"Authorization": "Bearer alice"}
        codes = [c.post("/ask", json={"question_id": "Q02"}, headers=alice).status_code for _ in range(3)]
        assert codes == [200, 200, 429]
        r = c.post("/ask", json={"question_id": "Q02"}, headers=alice)
        assert r.headers["retry-after"] == "1"
        assert r.json()["error"]["code"] == "rate_limited"
        # Another subject has its own bucket.
        assert c.post("/ask", json={"question_id": "Q02"}, headers={"Authorization": "Bearer bob"}).status_code == 200
        assert 'parity_denials_total{reason="rate_limited"}' in c.get("/metrics").text


def test_backend_failure_is_503_without_internals(tmp_path: Path) -> None:
    from parity_lab.ports import BackendError

    class Failing(FakeAdapter):
        def run(self, question, params):  # type: ignore[no-untyped-def]
            raise BackendError("neo4j query failed: secret detail")

    adapter = Failing("neo4j", {"procurement": {"D-001"}}, [])
    service = make_service({"neo4j": adapter}, AuditLog(tmp_path / "a.jsonl"))
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    with TestClient(create_app(lambda: Deps(settings, service, Verifier()))) as c:
        r = c.post("/ask", json={"question_id": "Q02"}, headers={"Authorization": "Bearer alice"})
    assert r.status_code == 503
    assert "secret" not in r.text


def test_unexpected_error_is_generic_500(tmp_path: Path) -> None:
    class Exploding(FakeAdapter):
        def run(self, question, params):  # type: ignore[no-untyped-def]
            raise RuntimeError("boom: internal detail")

    adapter = Exploding("neo4j", {"procurement": {"D-001"}}, [])
    service = make_service({"neo4j": adapter}, AuditLog(tmp_path / "b.jsonl"))
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    app = create_app(lambda: Deps(settings, service, Verifier()))
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.post(
            "/ask",
            json={"question_id": "Q02"},
            headers={"Authorization": "Bearer alice", "X-Request-ID": "req-12345678"},
        )
    assert r.status_code == 500
    assert r.json() == {"error": {"code": "internal_error", "message": "internal error", "request_id": "req-12345678"}}
    assert "boom" not in r.text
