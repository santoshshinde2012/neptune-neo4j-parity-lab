from __future__ import annotations

import pytest

from parity_lab.adapter.base import GraphAdapter
from parity_lab.auth import Principal
from parity_lab.checker import classify
from parity_lab.model import load_users
from parity_lab.questions import QUESTIONS
from parity_lab.service import AskService
from tests.conftest import SEED_DIR

pytestmark = pytest.mark.integration


def p(name: str, *groups: str) -> Principal:
    return Principal(f"it-{name}", name, tuple(sorted(groups)))


def test_versions_are_reported(adapters: dict[str, GraphAdapter]) -> None:
    assert "neo4j" in adapters["neo4j"].server_version().lower()
    assert "3.8.1" in adapters["gremlin"].server_version()


def test_group_reads_match(adapters: dict[str, GraphAdapter]) -> None:
    for groups in (["procurement"], ["risk"], ["legal"], ["finance"], ["procurement", "finance"], []):
        assert adapters["neo4j"].readable_documents(groups) == adapters["gremlin"].readable_documents(groups)


def test_golden_answers(service: AskService) -> None:
    carol = service.ask(p("carol", "legal"), "Q04", "gremlin")
    bob = service.ask(p("bob", "risk"), "Q04", "neo4j")
    assert [a[0] for a in carol.answers] == ["High"]
    assert carol.answers[0][1] == ("D-006-P2",)
    assert [a[0] for a in bob.answers] == ["Medium"]
    alice = service.ask(p("alice", "procurement"), "Q02", "neo4j")
    assert ("Orion Ltd", ("D-001-P1",)) in alice.answers


def test_no_groups_refused_on_every_backend(service: AskService) -> None:
    for backend in service.backends:
        assert service.ask(p("gina"), "Q01", backend).status == "refused"


@pytest.mark.parametrize("qid", [q for q in QUESTIONS if q != "Q13"])
def test_gremlin_matches_neo4j(service: AskService, qid: str) -> None:
    q = QUESTIONS[qid]
    for user in load_users(SEED_DIR):
        principal = p(user.username, *user.groups)
        base = service.ask(principal, qid, "neo4j")
        other = service.ask(principal, qid, "gremlin")
        assert base.normalized() == other.normalized(), user.username
        if classify(q, "1.5.0.1").kind == "rewrite":
            oc = service.ask(principal, qid, "neo4j-opencypher")
            assert base.normalized() == oc.normalized(), user.username
