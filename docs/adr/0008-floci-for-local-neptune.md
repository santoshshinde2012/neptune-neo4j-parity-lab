# 0008. Floci as the local Neptune emulator (neptune-local)

Date: 2026-12-05. Status: Accepted. Extends 0003.

## Context

Gremlin Server alone matches Neptune's Gremlin language level but none of the AWS-shaped parts: no cluster to discover, no engine version, no IAM signing. LocalStack has Neptune emulation with IAM enforcement but only on a paid plan and only up to TinkerPop 3.7.2. Floci, a free MIT-licensed AWS emulator, emulates the Neptune management API and runs a real Gremlin Server per cluster. Details and measurements are in `docs/local-neptune-options.md`.

## Decision

Add an optional compose profile, `neptune-local`, that runs Floci 2.6.0 (pinned by digest). Floci starts our `parity-lab/neptune-gremlin:3.8.1` image (Gremlin Server 3.8.1 with string IDs) for the cluster. The `neptune-local` backend finds the cluster with the boto3 `neptune` client and connects with a SigV4-signed handshake. `make up PROFILE=neptune-local` builds the image, starts Floci and creates the cluster; `make down` deletes it.

## Consequences

The lab exercises cluster discovery and request signing locally, at no cost. Floci does not check signatures, serve TLS, the Neptune data API or openCypher over HTTPS, so those stay phase 2 items. Floci needs the Docker socket, which is why it is an opt-in profile and not part of the default stack.
