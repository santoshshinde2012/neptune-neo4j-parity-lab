# 0006. Password grant only for the local demo client

Date: 2026-12-05. Status: Accepted.

## Context

Tests and the parity report need real Keycloak tokens for seven demo users without a browser.

## Decision

The `parity-cli` public client in the local realm allows the resource owner password grant. Demo users get one random password from `.env` (`PARITY_DEMO_PASSWORD`), injected into the realm at import time. Keycloak runs in `start-dev` mode on 127.0.0.1 only.

## Consequences

This is fine for a local lab and is not a pattern for real users. The password grant is deprecated in OAuth 2.1. A real deployment should use the authorization code flow with PKCE for people and client credentials for services, Keycloak in production mode with TLS, and secrets in a secret manager.
