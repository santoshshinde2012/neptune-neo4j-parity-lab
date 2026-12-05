"""Basic Prometheus metrics. Local timings are not a Neptune benchmark."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Histogram

REGISTRY = CollectorRegistry()

ASKS = Counter("parity_asks_total", "Questions asked, by backend and outcome", ["backend", "status"], registry=REGISTRY)
DENIALS = Counter(
    "parity_denials_total", "Requests refused before any evidence was read, by reason", ["reason"], registry=REGISTRY
)
CITATIONS_BLOCKED = Counter(
    "parity_citations_blocked_total",
    "Result rows dropped because a citation pointed at a document the asker cannot open",
    ["backend"],
    registry=REGISTRY,
)
QUERY_SECONDS = Histogram(
    "parity_query_seconds", "Graph query time in seconds (local only)", ["backend"], registry=REGISTRY
)
