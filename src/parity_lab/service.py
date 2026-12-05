"""The ask path: authorize in the app layer, gather evidence only from allowed documents, cite or refuse.

Deny by default: no groups, no readable documents, or a citation outside the allowed set all lead to the same
refusal, which does not say why and does not name any hidden source.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from parity_lab.adapter.base import GraphAdapter, QueryNotAvailable
from parity_lab.audit import AuditLog
from parity_lab.auth import Principal
from parity_lab.metrics import ASKS, CITATIONS_BLOCKED, DENIALS, QUERY_SECONDS
from parity_lab.model import Row, citation_document
from parity_lab.questions import Question

REFUSAL = "I could not find an answer in the documents you can open."
_MAX_STRING = 200
log = logging.getLogger("parity_lab.service")

Status = Literal["answered", "refused"]


class UnknownQuestion(LookupError):
    pass


class UnknownBackend(LookupError):
    pass


class InvalidParams(ValueError):
    pass


@dataclass(frozen=True)
class Answer:
    question: str
    backend: str
    status: Status
    answers: tuple[tuple[str, tuple[str, ...]], ...]
    message: str

    def normalized(self) -> dict[str, Any]:
        return {"status": self.status, "answers": {a: list(c) for a, c in self.answers}}

    def citations(self) -> list[str]:
        return sorted({c for _, cites in self.answers for c in cites})

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "backend": self.backend,
            "status": self.status,
            "message": self.message,
            "answers": [{"answer": a, "citations": list(c)} for a, c in self.answers],
        }


def merge_rows(rows: list[Row]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    merged: dict[str, set[str]] = {}
    for row in rows:
        merged.setdefault(row.answer, set()).update(row.citations)
    return tuple((answer, tuple(sorted(cites))) for answer, cites in sorted(merged.items()))


def build_params(question: Question, overrides: Mapping[str, Any] | None) -> dict[str, Any]:
    params = dict(question.params)
    for key, value in (overrides or {}).items():
        if key == "docs" or key not in question.params:
            raise InvalidParams(f"parameter {key!r} is not allowed for {question.id}")
        default = question.params[key]
        if isinstance(default, int) and isinstance(value, str) and value.isdigit():
            value = int(value)
        if type(value) is not type(default):
            raise InvalidParams(f"parameter {key!r} must be {type(default).__name__}")
        if isinstance(value, str) and len(value) > _MAX_STRING:
            raise InvalidParams(f"parameter {key!r} is too long")
        if key in question.choices and value not in question.choices[key]:
            raise InvalidParams(f"parameter {key!r} must be one of {list(question.choices[key])}")
        params[key] = value
    return params


class AskService:
    def __init__(
        self, adapters: Mapping[str, GraphAdapter], questions: Mapping[str, Question], audit: AuditLog
    ) -> None:
        self._adapters = dict(adapters)
        self._questions = questions
        self._audit = audit

    @property
    def backends(self) -> list[str]:
        return list(self._adapters)

    def adapter(self, backend: str) -> GraphAdapter:
        try:
            return self._adapters[backend]
        except KeyError as exc:
            raise UnknownBackend(backend) from exc

    def supports(self, question_id: str, backend: str) -> bool:
        return self.adapter(backend).supports(self._question(question_id))

    def _question(self, question_id: str) -> Question:
        try:
            return self._questions[question_id]
        except KeyError as exc:
            raise UnknownQuestion(question_id) from exc

    def _refuse(self, principal: Principal, question: Question, backend: str, reason: str) -> Answer:
        DENIALS.labels(reason).inc()
        ASKS.labels(backend, "refused").inc()
        self._audit.record(
            "access_denied", subject=principal.subject, question=question.id, backend=backend, reason=reason
        )
        log.info(
            "refused",
            extra={"subject": principal.subject, "question": question.id, "backend": backend, "reason": reason},
        )
        return Answer(question.id, backend, "refused", (), REFUSAL)

    def ask(
        self, principal: Principal, question_id: str, backend: str, overrides: Mapping[str, Any] | None = None
    ) -> Answer:
        question = self._question(question_id)
        adapter = self.adapter(backend)
        if not adapter.supports(question):
            raise QueryNotAvailable(f"{question.id} has no form for {backend}")
        params = build_params(question, overrides)

        if not principal.groups:
            return self._refuse(principal, question, backend, "no_groups")
        docs = adapter.readable_documents(principal.groups)
        if not docs:
            return self._refuse(principal, question, backend, "no_readable_documents")
        params["docs"] = sorted(docs)

        with QUERY_SECONDS.labels(backend).time():
            rows = adapter.run(question, params)

        safe: list[Row] = []
        blocked = 0
        for row in rows:
            if not row.citations or any(citation_document(c) not in docs for c in row.citations):
                blocked += 1
                continue
            safe.append(row)
        if blocked:
            CITATIONS_BLOCKED.labels(backend).inc(blocked)
            self._audit.record(
                "citation_blocked", subject=principal.subject, question=question.id, backend=backend, rows=blocked
            )

        answers = merge_rows(safe)
        status: Status = "answered" if answers else "refused"
        message = "" if answers else REFUSAL
        result = Answer(question.id, backend, status, answers, message)
        ASKS.labels(backend, status).inc()
        self._audit.record(
            "ask_answered" if answers else "ask_refused",
            subject=principal.subject,
            groups=list(principal.groups),
            question=question.id,
            backend=backend,
            citations=result.citations(),
        )
        log.info(
            "asked",
            extra={
                "subject": principal.subject,
                "question": question.id,
                "backend": backend,
                "status": status,
                "citation_count": len(result.citations()),
            },
        )
        return result
