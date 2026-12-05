"""The ask path: authorize, gather evidence only from allowed documents, cite or refuse.

Deny by default: no groups, no readable documents, or a citation outside the allowed set all lead to the same
refusal, which does not say why and does not name any hidden source. The service only orchestrates; the policy is in
`authorization`, parameter rules in `params`, and audit, metrics and logs behind the `AskObserver` port.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from parity_lab.auth import Principal
from parity_lab.authorization import DocumentAuthorizer
from parity_lab.model import Row
from parity_lab.params import InvalidParams, build_params
from parity_lab.ports import AskObserver, QueryNotAvailable, ReadableGraph
from parity_lab.questions import Question

REFUSAL = "I could not find an answer in the documents you can open."
Status = Literal["answered", "refused"]

__all__ = ["REFUSAL", "Answer", "AskService", "InvalidParams", "UnknownBackend", "UnknownQuestion", "build_params"]


class UnknownQuestion(LookupError):
    pass


class UnknownBackend(LookupError):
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


class AskService:
    def __init__(
        self,
        backends: Mapping[str, ReadableGraph],
        questions: Mapping[str, Question],
        observer: AskObserver,
        authorizer: DocumentAuthorizer | None = None,
    ) -> None:
        self._backends = dict(backends)
        self._questions = questions
        self._observer = observer
        self._authorizer = authorizer or DocumentAuthorizer()

    @property
    def backends(self) -> list[str]:
        return list(self._backends)

    @property
    def observer(self) -> AskObserver:
        return self._observer

    def backend(self, name: str) -> ReadableGraph:
        try:
            return self._backends[name]
        except KeyError as exc:
            raise UnknownBackend(name) from exc

    def supports(self, question_id: str, backend: str) -> bool:
        return self.backend(backend).supports(self._question(question_id))

    def _question(self, question_id: str) -> Question:
        try:
            return self._questions[question_id]
        except KeyError as exc:
            raise UnknownQuestion(question_id) from exc

    def _refusal(self, question: Question, backend: str) -> Answer:
        return Answer(question.id, backend, "refused", (), REFUSAL)

    def ask(
        self, principal: Principal, question_id: str, backend: str, overrides: Mapping[str, Any] | None = None
    ) -> Answer:
        question = self._question(question_id)
        graph = self.backend(backend)
        if not graph.supports(question):
            raise QueryNotAvailable(f"{question.id} has no form for {backend}")
        params = build_params(question, overrides)

        decision = self._authorizer.decide(principal, graph)
        if decision.denied:
            self._observer.refused(principal, question.id, backend, decision.reason)
            return self._refusal(question, backend)
        params["docs"] = sorted(decision.allowed)

        with self._observer.timed(backend):
            rows = graph.run(question, params)
        safe, blocked = self._authorizer.filter_rows(rows, decision.allowed)
        if blocked:
            self._observer.citations_blocked(principal, question.id, backend, blocked)

        answers = merge_rows(safe)
        result = Answer(question.id, backend, "answered", answers, "") if answers else self._refusal(question, backend)
        self._observer.answered(principal, question.id, backend, result.status, result.citations())
        return result
