from __future__ import annotations

import json
import logging

import pytest

from parity_lab.config import Settings
from parity_lab.logs import JsonFormatter, configure_logging


def test_json_formatter_redacts_secrets() -> None:
    record = logging.LogRecord("parity", logging.INFO, __file__, 1, "asked %s", ("Q01",), None)
    record.subject = "s1"
    record.token = "eyJ.secret"
    payload = json.loads(JsonFormatter().format(record))
    assert payload["msg"] == "asked Q01"
    assert payload["subject"] == "s1"
    assert payload["token"] == "[redacted]"


def test_configure_logging_sets_json_handler() -> None:
    configure_logging("debug")
    root = logging.getLogger()
    assert isinstance(root.handlers[0].formatter, JsonFormatter)
    assert root.level == logging.DEBUG


def test_settings_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PARITY_KEYCLOAK_URL", "http://kc:8080/")
    monkeypatch.setenv("PARITY_KEYCLOAK_REALM", "r1")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.issuer == "http://kc:8080/realms/r1"
    assert s.jwks_url.endswith("/protocol/openid-connect/certs")
    assert s.token_url.endswith("/protocol/openid-connect/token")
    assert s.neo4j_password.get_secret_value() == ""
