# Security policy

## Scope

This is a local lab with synthetic data. It is not meant to run in production. Even so, reports about the access control logic, token checks, secret handling, the audit log or the supply chain are welcome.

## Supported versions

Only the latest release and `main` get fixes.

## Reporting a problem

Please do not open a public issue for a security problem. Use GitHub's [private vulnerability reporting](https://github.com/santoshshinde2012/neptune-neo4j-parity-lab/security/advisories/new) on this repository (Security tab, "Report a vulnerability"). I aim to acknowledge reports within 5 working days and to agree on a fix and disclosure date with you.

## Practices in this repo

- **Secrets.** None are committed. `make env` generates local passwords into a gitignored `.env` (mode 600). gitleaks runs as a pre-commit hook, and `make secrets-scan` scans the full history. Logs redact token and password fields, `parity config` masks secrets, and settings errors never echo values.
- **Access.** Deny by default. Tokens are verified with RS256 against the realm's JWKS, with issuer, audience and expiry checks. Every hop of every query is filtered to the caller's readable documents, and any row citing another document is dropped. See the [threat model](docs/threat-model.md).
- **Supply chain.** Python dependencies are locked (`uv.lock`) and audited with pip-audit (`make audit-deps`). Container images are pinned by digest. Dependabot proposes updates weekly. CycloneDX SBOMs (`make sbom`) and Trivy image scans (`make scan-images`) run locally. Current scan results: [docs/security/scan-findings.md](docs/security/scan-findings.md).
- **Containers.** All services publish ports on 127.0.0.1 only, drop all Linux capabilities and set `no-new-privileges`. The API image runs as a non-root user on a read-only file system.
