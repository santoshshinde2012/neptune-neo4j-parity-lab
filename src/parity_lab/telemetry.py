"""The default `AskObserver`: one place that turns ask outcomes into audit entries, metrics and JSON logs."""

from __future__ import annotations

import logging
from typing import Any

from parity_lab.auth import Principal
from parity_lab.metrics import ASKS, CITATIONS_BLOCKED, DENIALS, QUERY_SECONDS
from parity_lab.ports import AuditPort

log = logging.getLogger("parity_lab.service")


class TelemetryObserver:
    def __init__(self, audit: AuditPort) -> None:
        self._audit = audit

    def refused(self, principal: Principal, question: str, backend: str, reason: str) -> None:
        DENIALS.labels(reason).inc()
        ASKS.labels(backend, "refused").inc()
        self._audit.record(
            "access_denied", subject=principal.subject, question=question, backend=backend, reason=reason
        )
        log.info(
            "refused", extra={"subject": principal.subject, "question": question, "backend": backend, "reason": reason}
        )

    def citations_blocked(self, principal: Principal, question: str, backend: str, rows: int) -> None:
        CITATIONS_BLOCKED.labels(backend).inc(rows)
        self._audit.record("citation_blocked", subject=principal.subject, question=question, backend=backend, rows=rows)

    def answered(self, principal: Principal, question: str, backend: str, status: str, citations: list[str]) -> None:
        ASKS.labels(backend, status).inc()
        self._audit.record(
            "ask_answered" if status == "answered" else "ask_refused",
            subject=principal.subject,
            groups=list(principal.groups),
            question=question,
            backend=backend,
            citations=citations,
        )
        log.info(
            "asked",
            extra={
                "subject": principal.subject,
                "question": question,
                "backend": backend,
                "status": status,
                "citation_count": len(citations),
            },
        )

    def token_rejected(self, path: str) -> None:
        DENIALS.labels("invalid_token").inc()
        self._audit.record("token_invalid", path=path)

    def timed(self, backend: str) -> Any:
        return QUERY_SECONDS.labels(backend).time()
