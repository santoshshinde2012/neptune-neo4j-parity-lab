"""Retries, the rate limiter, request IDs in logs, and fail-fast settings."""

from __future__ import annotations

import json
import logging

import pytest
from pydantic import ValidationError

from parity_lab.cli import main
from parity_lab.config import Settings
from parity_lab.context import RequestIdFilter, new_request_id, reset_request_id, set_request_id
from parity_lab.logs import JsonFormatter
from parity_lab.resilience import RateLimiter, retry_call


def test_retry_call_backs_off_then_succeeds() -> None:
    calls: list[int] = []
    sleeps: list[float] = []

    def flaky() -> str:
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError("blip")
        return "ok"

    out = retry_call(flaky, attempts=3, base_delay=0.1, retry_on=(OSError,), what="t", sleep=sleeps.append)
    assert out == "ok"
    assert sleeps == [0.1, 0.2]


def test_retry_call_gives_up_and_does_not_retry_other_errors() -> None:
    def down() -> None:
        raise ConnectionError("down")

    with pytest.raises(ConnectionError):
        retry_call(down, attempts=2, base_delay=0, retry_on=(OSError,), what="t", sleep=lambda _: None)
    calls: list[int] = []

    def bad() -> None:
        calls.append(1)
        raise ValueError("query error")

    with pytest.raises(ValueError):
        retry_call(bad, attempts=5, base_delay=0, retry_on=(OSError,), what="t", sleep=lambda _: None)
    assert calls == [1]


def test_rate_limiter_refills() -> None:
    now = [0.0]
    limiter = RateLimiter(60, clock=lambda: now[0])
    assert all(limiter.allow("a") for _ in range(60))
    assert not limiter.allow("a")
    now[0] += 1.0
    assert limiter.allow("a")
    assert RateLimiter(0).allow("x") and not RateLimiter(0).enabled


def test_request_id_reaches_log_lines() -> None:
    record = logging.LogRecord("parity_lab.api", logging.INFO, __file__, 1, "hello", None, None)
    token = set_request_id(new_request_id("abc-12345678"))
    try:
        RequestIdFilter().filter(record)
    finally:
        reset_request_id(token)
    assert json.loads(JsonFormatter().format(record))["request_id"] == "abc-12345678"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("gremlin_url", "http://localhost:8182"),
        ("neo4j_uri", "localhost:7687"),
        ("keycloak_url", "ftp://kc"),
        ("target_engine", "1.5"),
        ("api_port", 0),
        ("query_timeout_seconds", 0),
        ("log_level", "LOUD"),
        ("backends", "Neo4j!"),
        ("backends", " , "),
    ],
)
def test_settings_fail_fast(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})  # type: ignore[call-arg]


def test_settings_accept_good_values_and_mask_secrets() -> None:
    s = Settings(_env_file=None, log_level="debug", neo4j_password="hunter2-not-real")  # type: ignore[call-arg]
    assert s.log_level == "DEBUG"
    masked = s.masked()
    assert masked["neo4j_password"] == "********"
    assert masked["demo_password"] == ""
    assert "hunter2" not in json.dumps(masked, default=str)
    internal = Settings(_env_file=None, keycloak_internal_url="http://keycloak:8080")  # type: ignore[call-arg]
    assert internal.jwks_url.startswith("http://keycloak:8080/realms/parity/")
    assert internal.issuer.startswith("http://127.0.0.1:28080/")


def test_cli_reports_bad_settings_without_values(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PARITY_GREMLIN_URL", "http://not-a-websocket-secretvalue")
    assert main(["check"]) == 2
    err = capsys.readouterr().err
    assert "PARITY_GREMLIN_URL" in err
    assert "secretvalue" not in err


def test_cli_config_masks_secrets(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("PARITY_NEO4J_PASSWORD", "very-secret-value")
    assert main(["config"]) == 0
    out = capsys.readouterr().out
    assert "very-secret-value" not in out
    assert json.loads(out)["neo4j_password"] == "********"


def test_gremlin_reads_reconnect_on_network_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    from parity_lab.backends.gremlin import GremlinAdapter

    adapter = GremlinAdapter("ws://127.0.0.1:1/gremlin", 1.0, "test", retry_attempts=3, retry_base_delay=0)
    monkeypatch.setattr(adapter, "_g", lambda: "g")
    resets: list[int] = []
    monkeypatch.setattr(adapter, "_reset", lambda: resets.append(1))
    attempts: list[int] = []

    def read(g: str) -> list[str]:
        attempts.append(1)
        if len(attempts) == 1:
            raise ConnectionResetError("dropped")
        return [g]

    assert adapter._read(read) == ["g"]
    assert resets == [1]


def test_gremlin_connect_failure_is_a_backend_error() -> None:
    from parity_lab.backends.gremlin import GremlinAdapter
    from parity_lab.ports import BackendError

    adapter = GremlinAdapter("ws://127.0.0.1:1/gremlin", 1.0, "test", retry_attempts=2, retry_base_delay=0)
    with pytest.raises(BackendError, match="not reachable"):
        adapter.readable_documents(["procurement"])
