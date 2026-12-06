# Scan findings

Results of the local scans run on 2026-12-06 with the same settings CI uses, and rechecked the same evening after looking for newer patched digests on each version line. Trivy 0.76.2 with `--ignore-unfixed --severity HIGH,CRITICAL` (only findings that have a fixed version upstream), pip-audit 2.10.1 and gitleaks 8.30.1. CI writes fresh results on every run (job summaries, SBOM artifacts, the Security tab), so treat this page as a snapshot.

## Summary

| Target | Result | How it is handled |
| --- | --- | --- |
| Python dependencies (`uv.lock`, pip-audit) | No known vulnerabilities | Gate in CI |
| Secrets (gitleaks, full git history, staged and unstaged changes) | No leaks | Gate in CI and in pre-commit |
| API image `parity-lab/api:local` | 0 HIGH, 0 CRITICAL | Gate in CI (fails on any fixable HIGH or CRITICAL) |
| Floci Gremlin image `parity-lab/neptune-gremlin:3.8.1` (built here) | OS: 0. Java libraries: 41 HIGH, 1 CRITICAL | Accepted, see below |
| `neo4j:2026.10.2-community-trixie` (pinned) | OS: 7 HIGH. Java libraries: 4 HIGH | Report only |
| `tinkerpop/gremlin-server:3.8.1` (pinned) | OS: 61 HIGH, 3 CRITICAL. Java libraries: 41 HIGH, 1 CRITICAL | Report only |
| `quay.io/keycloak/keycloak:26.8.2` (pinned) | OS: 3 HIGH. Java libraries: 1 HIGH | Report only |
| `floci/floci:2.6.0` (pinned) | 0 | Report only |

## What was fixed

- **API image: 7 HIGH to 0.** The first build had fixable HIGH findings in Debian's OpenSSL and zstd packages from the slim base image. The runtime stage now runs `apt-get -y upgrade` on top of the digest-pinned base, and the build is gated on Trivy.
- **Floci Gremlin image: OS findings to 0.** The image Floci starts for each Neptune cluster now runs `apk upgrade` on top of Gremlin Server 3.8.1, which removed every Alpine finding (106 HIGH findings before, 42 after, all in bundled Java libraries).
- **gitleaks noise.** A plain directory scan flagged only the gitignored `.env` with local generated passwords. `make secrets-scan` now scans git history plus staged and unstaged changes, which is what can leak.

## Recheck of official digests (2026-12-06, evening)

The latest published index digest was compared with the pin in `docker-compose.yml` (and `deploy/floci/Dockerfile.gremlin` for Gremlin Server). No newer patch release exists on any of these version lines, and no rebuilt digest is waiting to be adopted.

| Image | Latest on the version line | Pin matches? | Fixable HIGH/CRITICAL before | After |
| --- | --- | --- | ---: | ---: |
| `neo4j:2026.10.2-community-trixie` | `sha256:b7e43b361ed0...` (already pinned in #6; no 2026.10.3) | yes | OS 7 HIGH, Java 4 HIGH | unchanged |
| `tinkerpop/gremlin-server:3.8.1` | `sha256:d7b23b4b6773...` (3.8.1 stays pinned to match Neptune 1.5.0.1) | yes | OS 61 HIGH + 3 CRITICAL, Java 41 HIGH + 1 CRITICAL | unchanged |
| `quay.io/keycloak/keycloak:26.8.2` | same digest as the `26.8.2-3` rebuild, `sha256:7e66a96e4739...` | yes | OS 3 HIGH, Java 1 HIGH | unchanged |
| `floci/floci:2.6.0` | current pin | yes | 0 | unchanged |

## What is accepted, and why

- **Gremlin Server 3.8.1 Java libraries** (Netty 4.1.125, including a CRITICAL SNI routing issue fixed in 4.1.137; Jackson; Commons BeanUtils). The lab pins 3.8.1 because it is the TinkerPop line Neptune 1.5 supports ([ADR 0003](../adr/0003-gremlin-server-as-local-stand-in.md)). Moving to a newer line would change what is being compared. The server listens on 127.0.0.1 only, runs synthetic data, and is not part of the API image. There is no newer 3.8.1 digest to take.
- **Neo4j 2026.10.2** (Debian OpenSSL and zstd; Jackson core and databind). 2026.10.2 is the current 2026.10.x release, and the pinned digest is the latest published for `2026.10.2-community-trixie`. Dependabot will raise the next Neo4j release.
- **Keycloak 26.8.2** (Red Hat OpenSSL packages; Guava). The official `26.8.2-3` rebuild uses the same digest already pinned. Development realm only, on 127.0.0.1.

These images are third-party, used only for the local lab, and never shipped. The CI job `Image scan (<name>)` in the Security workflow writes their current findings to the job summary on every run, so a change upstream shows up without anyone running a scan by hand.

## Code scanning (CodeQL and Scorecard, first run on main)

- **CodeQL `py/log-injection` (medium), `api.py`.** The 503 log line included the backend name from the request body. Only known backend names reach that line, but the code now logs `unknown` for anything that is not a registered backend, so no caller text reaches the logs. Fixed after v0.1.0.
- **CodeQL `py/side-effect-in-assert`, one unit test.** The call under test now runs before the `assert`. Fixed after v0.1.0.
- **CodeQL `py/ineffectual-statement` (note, 9).** These are the `...` bodies of `typing.Protocol` methods in `ports.py`, `auth.py` and `api.py`, which is the standard way to declare a protocol. Dismissed as false positives.
- **Scorecard.** Open checks are about repository settings and age, not code: required approving reviews (left off on purpose for a one-maintainer repository; branch protection is otherwise in place, see [best-practices-audit.md](../best-practices-audit.md)), "Maintained" (the repository is younger than 90 days), the OpenSSF Best Practices badge, fuzzing (not planned for a lab), and SAST coverage of older commits (CodeQL runs on every commit from now on).
- **Dependency review** needs the repository's dependency graph, which was turned on (with Dependabot alerts) for this release.

## How to reproduce

```bash
make audit-deps      # pip-audit on the hashed export of uv.lock
make secrets-scan    # gitleaks: history, staged, unstaged
make image && make scan-images   # Trivy on the pinned images and the API image
trivy image --ignore-unfixed --severity HIGH,CRITICAL parity-lab/neptune-gremlin:3.8.1
make sbom            # CycloneDX SBOM at var/sbom.cdx.json
```
