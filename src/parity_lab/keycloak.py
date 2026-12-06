"""Development helper: get a token for a made-up demo user with the password grant.

The password grant is enabled only on the local demo client so tests and the report can sign in without a browser.
Do not enable it for real users (see docs/adr/0006-dev-only-password-grant.md).
"""

from __future__ import annotations

import httpx

from parity_lab.config import Settings


class SignInError(Exception):
    pass


def password_grant(settings: Settings, username: str, password: str | None = None) -> str:
    secret = password if password is not None else settings.demo_password.get_secret_value()
    if not secret:
        raise SignInError("PARITY_DEMO_PASSWORD is not set; run make env")
    # Retries cover connection failures only (httpx transport retries); a rejected sign-in is never retried.
    transport = httpx.HTTPTransport(retries=settings.retry_attempts - 1)
    try:
        with httpx.Client(transport=transport, timeout=settings.connect_timeout_seconds * 2) as client:
            response = client.post(
                settings.token_url,
                data={
                    "grant_type": "password",
                    "client_id": settings.keycloak_client_id,
                    "username": username,
                    "password": secret,
                    "scope": "openid",
                },
            )
    except httpx.HTTPError as exc:
        raise SignInError(f"keycloak is not reachable ({type(exc).__name__})") from exc
    if response.status_code != 200:
        raise SignInError(f"sign-in failed for {username} (HTTP {response.status_code})")
    token = response.json().get("access_token")
    if not isinstance(token, str):
        raise SignInError("no access token in the response")
    return token
