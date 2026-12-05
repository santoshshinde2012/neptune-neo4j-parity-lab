"""Verify Keycloak OIDC access tokens and turn them into a Principal. Deny by default."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol

import jwt

from parity_lab.config import Settings

_GROUP_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class AuthError(Exception):
    """The token is missing, malformed, expired, or not for this API."""


@dataclass(frozen=True)
class Principal:
    subject: str
    username: str
    groups: tuple[str, ...]


class SigningKeySource(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> Any: ...


def normalize_groups(raw: Any) -> tuple[str, ...]:
    """Accept names or full paths ("/risk"), keep only well-formed names, sorted and unique."""
    if not isinstance(raw, Iterable) or isinstance(raw, str | bytes):
        return ()
    names = set()
    for item in raw:
        if not isinstance(item, str):
            continue
        name = item.strip().rsplit("/", 1)[-1].lower()
        if _GROUP_NAME.match(name):
            names.add(name)
    return tuple(sorted(names))


class TokenVerifier:
    def __init__(self, issuer: str, audience: str, keys: SigningKeySource, leeway_seconds: int = 5) -> None:
        self._issuer = issuer
        self._audience = audience
        self._keys = keys
        self._leeway = leeway_seconds

    @classmethod
    def from_settings(cls, settings: Settings) -> TokenVerifier:
        keys = jwt.PyJWKClient(settings.jwks_url, cache_keys=True, lifespan=300, timeout=10)
        return cls(settings.issuer, settings.keycloak_audience, keys)

    def verify(self, token: str | None) -> Principal:
        if not token:
            raise AuthError("missing token")
        try:
            key = self._keys.get_signing_key_from_jwt(token).key
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except (jwt.PyJWTError, KeyError, ValueError) as exc:
            raise AuthError("invalid token") from exc
        subject = str(claims["sub"])
        return Principal(
            subject=subject,
            username=str(claims.get("preferred_username", subject)),
            groups=normalize_groups(claims.get("groups", [])),
        )
