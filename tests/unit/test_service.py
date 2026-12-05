from __future__ import annotations

import pytest

from parity_lab.adapter.base import QueryNotAvailable
from parity_lab.audit import AuditLog
from parity_lab.auth import Principal
from parity_lab.model import Row
from parity_lab.questions import QUESTIONS
from parity_lab.service import REFUSAL, AskService, InvalidParams, UnknownBackend, UnknownQuestion, build_params
from tests.conftest import FakeAdapter

READS = {"procurement": {"D-001", "D-005"}, "legal": {"D-006"}}
ALICE = Principal("sub-alice", "alice", ("procurement",))


def service_with(rows: list[Row], audit: AuditLog, supported: bool = True) -> tuple[AskService, FakeAdapter]:
    adapter = FakeAdapter("fake", READS, rows, supported)
    return AskService({"fake": adapter}, QUESTIONS, audit), adapter


def test_answer_with_allowed_citations(audit: AuditLog) -> None:
    svc, adapter = service_with([Row("Orion Ltd", ("D-001-P1",)), Row("Orion Ltd", ("D-005-P1",))], audit)
    answer = svc.ask(ALICE, "Q02", "fake")
    assert answer.status == "answered"
    assert answer.answers == (("Orion Ltd", ("D-001-P1", "D-005-P1")),)
    assert adapter.last_params is not None
    assert adapter.last_params["docs"] == ["D-001", "D-005"]


def test_no_groups_is_refused_before_any_read(audit: AuditLog) -> None:
    svc, adapter = service_with([Row("x", ("D-001-P1",))], audit)
    answer = svc.ask(Principal("sub-gina", "gina", ()), "Q02", "fake")
    assert answer.status == "refused"
    assert answer.message == REFUSAL
    assert adapter.last_params is None
    assert '"reason": "no_groups"' in audit.path.read_text()


def test_groups_without_documents_are_refused(audit: AuditLog) -> None:
    svc, adapter = service_with([Row("x", ("D-001-P1",))], audit)
    answer = svc.ask(Principal("s", "u", ("unknown",)), "Q02", "fake")
    assert answer.status == "refused"
    assert adapter.last_params is None


def test_rows_citing_hidden_documents_are_dropped(audit: AuditLog) -> None:
    rows = [Row("leak", ("D-001-P1", "D-006-P2")), Row("ok", ("D-005-P1",)), Row("uncited", ())]
    svc, _ = service_with(rows, audit)
    answer = svc.ask(ALICE, "Q02", "fake")
    assert answer.answers == (("ok", ("D-005-P1",)),)
    assert "citation_blocked" in audit.path.read_text()
    assert "D-006" not in str(answer.to_dict())


def test_refusal_is_uniform(audit: AuditLog) -> None:
    svc, _ = service_with([Row("leak", ("D-006-P2",))], audit)
    hidden = svc.ask(ALICE, "Q02", "fake")
    nothing = svc.ask(Principal("s", "u", ()), "Q02", "fake")
    assert hidden.to_dict() | {"backend": ""} == nothing.to_dict() | {"backend": ""}


def test_unknown_question_and_backend(audit: AuditLog) -> None:
    svc, _ = service_with([], audit)
    with pytest.raises(UnknownQuestion):
        svc.ask(ALICE, "Q99", "fake")
    with pytest.raises(UnknownBackend):
        svc.ask(ALICE, "Q02", "nope")


def test_unsupported_question(audit: AuditLog) -> None:
    svc, _ = service_with([], audit, supported=False)
    with pytest.raises(QueryNotAvailable):
        svc.ask(ALICE, "Q13", "fake")


def test_build_params_rules() -> None:
    q14, q16 = QUESTIONS["Q14"], QUESTIONS["Q16"]
    assert build_params(q14, {"field": "region"})["field"] == "region"
    assert build_params(q16, {"n": "3"})["n"] == 3
    for bad in ({"docs": ["D-006"]}, {"field": "password"}, {"other": "x"}):
        with pytest.raises(InvalidParams):
            build_params(q14, bad)
    with pytest.raises(InvalidParams):
        build_params(q16, {"n": "three"})
    with pytest.raises(InvalidParams):
        build_params(QUESTIONS["Q02"], {"part": "x" * 500})


def test_docs_cannot_be_injected(audit: AuditLog) -> None:
    svc, _ = service_with([], audit)
    with pytest.raises(InvalidParams):
        svc.ask(ALICE, "Q02", "fake", {"docs": ["D-006"]})
