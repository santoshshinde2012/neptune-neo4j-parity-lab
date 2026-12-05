from __future__ import annotations

from parity_lab.auth import Principal
from parity_lab.authorization import DocumentAuthorizer
from parity_lab.model import Row


class Access:
    def __init__(self, docs: set[str]) -> None:
        self.docs = docs
        self.calls = 0

    def readable_documents(self, groups: object) -> set[str]:
        self.calls += 1
        return self.docs


def test_no_groups_is_denied_without_asking_the_graph() -> None:
    access = Access({"D-001"})
    decision = DocumentAuthorizer().decide(Principal("s", "u", ()), access)
    assert decision.denied and decision.reason == "no_groups"
    assert access.calls == 0


def test_groups_without_documents_are_denied() -> None:
    decision = DocumentAuthorizer().decide(Principal("s", "u", ("x",)), Access(set()))
    assert decision.denied and decision.reason == "no_readable_documents"


def test_allowed_documents() -> None:
    decision = DocumentAuthorizer().decide(Principal("s", "u", ("x",)), Access({"D-001", "D-002"}))
    assert not decision.denied
    assert decision.allowed == frozenset({"D-001", "D-002"})


def test_filter_rows_drops_any_row_with_a_hidden_or_missing_citation() -> None:
    rows = [Row("ok", ("D-001-P1",)), Row("mixed", ("D-001-P1", "D-006-P1")), Row("none", ())]
    safe, blocked = DocumentAuthorizer.filter_rows(rows, frozenset({"D-001"}))
    assert safe == [Row("ok", ("D-001-P1",))]
    assert blocked == 2
