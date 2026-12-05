from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from parity_lab.auth import AuthError, TokenVerifier, normalize_groups

ISSUER = "http://127.0.0.1:28080/realms/parity"
AUDIENCE = "parity-api"


@dataclass
class _Key:
    key: Any


class FakeKeys:
    def __init__(self, public_key: Any) -> None:
        self._public = public_key

    def get_signing_key_from_jwt(self, token: str) -> _Key:
        jwt.get_unverified_header(token)
        return _Key(self._public)


@pytest.fixture(scope="module")
def keypair() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def verifier(keypair: rsa.RSAPrivateKey) -> TokenVerifier:
    return TokenVerifier(ISSUER, AUDIENCE, FakeKeys(keypair.public_key()), leeway_seconds=0)


def make_token(key: rsa.RSAPrivateKey, **overrides: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": ISSUER,
        "aud": [AUDIENCE, "account"],
        "sub": "user-1",
        "iat": now,
        "exp": now + 300,
        "preferred_username": "alice",
        "groups": ["procurement"],
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test"})


def test_valid_token_gives_principal(verifier: TokenVerifier, keypair: rsa.RSAPrivateKey) -> None:
    principal = verifier.verify(make_token(keypair, groups=["/risk", "procurement"]))
    assert principal.subject == "user-1"
    assert principal.username == "alice"
    assert principal.groups == ("procurement", "risk")


def test_token_without_groups_has_no_groups(verifier: TokenVerifier, keypair: rsa.RSAPrivateKey) -> None:
    assert verifier.verify(make_token(keypair, groups=None)).groups == ()


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": int(time.time()) - 10},
        {"aud": "someone-else"},
        {"iss": "http://evil.example/realms/parity"},
        {"sub": None},
    ],
)
def test_bad_claims_are_rejected(
    verifier: TokenVerifier, keypair: rsa.RSAPrivateKey, overrides: dict[str, Any]
) -> None:
    with pytest.raises(AuthError):
        verifier.verify(make_token(keypair, **overrides))


def test_wrong_signature_is_rejected(verifier: TokenVerifier) -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(AuthError):
        verifier.verify(make_token(other))


def test_hs256_and_none_are_rejected(verifier: TokenVerifier) -> None:
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": "x", "iat": now, "exp": now + 60}
    with pytest.raises(AuthError):
        verifier.verify(jwt.encode(claims, "secret-key-that-is-long-enough-for-hs256", algorithm="HS256"))
    with pytest.raises(AuthError):
        verifier.verify(jwt.encode(claims, None, algorithm="none"))  # type: ignore[arg-type]


@pytest.mark.parametrize("token", [None, "", "not-a-jwt"])
def test_missing_or_garbage_token(verifier: TokenVerifier, token: str | None) -> None:
    with pytest.raises(AuthError):
        verifier.verify(token)


def test_normalize_groups() -> None:
    assert normalize_groups(["/Risk", "legal", "legal", "../bad group", 3, "/a/b/finance"]) == (
        "finance",
        "legal",
        "risk",
    )
    assert normalize_groups("risk") == ()
    assert normalize_groups(None) == ()
