from __future__ import annotations

import base64
import json
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient

from parity_lab.api import create_app
from parity_lab.auth import AuthError, TokenVerifier
from parity_lab.config import Settings
from parity_lab.keycloak import SignInError, password_grant
from parity_lab.service import AskService

pytestmark = pytest.mark.integration


def test_token_groups_come_from_keycloak(settings: Settings, verifier: TokenVerifier) -> None:
    erin = verifier.verify(password_grant(settings, "erin"))
    assert erin.groups == ("procurement", "risk")
    assert erin.username == "erin"
    assert verifier.verify(password_grant(settings, "gina")).groups == ()


def test_wrong_password_fails(settings: Settings) -> None:
    with pytest.raises(SignInError):
        password_grant(settings, "alice", "definitely-wrong")


def test_tampered_token_is_rejected(settings: Settings, verifier: TokenVerifier) -> None:
    token = password_grant(settings, "alice")
    header, _, signature = token.split(".")
    claims = jwt.decode(token, options={"verify_signature": False})
    claims["groups"] = ["legal"]
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    with pytest.raises(AuthError):
        verifier.verify(f"{header}.{forged}.{signature}")


def test_api_with_real_tokens(settings: Settings, service: AskService, verifier: TokenVerifier) -> None:
    deps = SimpleNamespace(settings=settings, service=service, verifier=verifier, close=lambda: None)
    with TestClient(create_app(lambda: deps)) as client:  # type: ignore[arg-type,return-value]
        assert client.post("/ask", json={"question_id": "Q04"}).status_code == 401
        carol = {"Authorization": f"Bearer {password_grant(settings, 'carol')}"}
        alice = {"Authorization": f"Bearer {password_grant(settings, 'alice')}"}
        r = client.post("/ask", json={"question_id": "Q04", "backend": "gremlin"}, headers=carol)
        assert r.status_code == 200
        assert r.json()["answers"][0]["answer"] == "High"
        refused = client.post("/ask", json={"question_id": "Q04"}, headers=alice).json()
        assert refused["status"] in {"answered", "refused"}
        assert "D-006" not in str(refused)
        assert "parity_asks_total" in client.get("/metrics").text
