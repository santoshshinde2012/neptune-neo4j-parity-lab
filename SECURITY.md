# Security policy

## Scope

This is a local lab with synthetic data. It is not meant to run in production. Even so, reports about the access control logic, token checks, secret handling or the audit log are welcome.

## Reporting a problem

Please do not open a public issue for a security problem. Use GitHub's private vulnerability reporting on this repository (Security tab, "Report a vulnerability"). I will reply as soon as I can.

## Practices in this repo

- No secrets are committed. Local passwords are generated into a gitignored `.env`.
- Container images are pinned by digest, run with all Linux capabilities dropped and `no-new-privileges`, and publish ports on 127.0.0.1 only.
- Tokens are verified with RS256 against the realm's JWKS, with issuer, audience and expiry checks.
- Access is denied by default. Logs redact token and password fields, and the audit log stores IDs only.
