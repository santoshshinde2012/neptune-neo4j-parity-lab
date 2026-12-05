# 0001. Record architecture decisions

Date: 2026-12-05. Status: Accepted.

## Context

The lab makes a few choices that a reader could easily question later, such as why Neptune itself is not used and where access is enforced.

## Decision

We keep short decision records in `docs/adr`, one file per decision, numbered in order. Each has context, the decision and its consequences. A changed decision gets a new record that supersedes the old one.

## Consequences

Reviewers can see why the lab looks the way it does without reading the code.
