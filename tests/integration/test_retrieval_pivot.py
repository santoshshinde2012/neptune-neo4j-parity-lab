"""The retrieval-pivot leak, checked on every live backend (needs make up and make seed)."""

from __future__ import annotations

import pytest

from parity_lab.auth import Principal
from parity_lab.model import load_users
from parity_lab.pivot import run_pivot_probe
from parity_lab.ports import GraphBackend
from tests.conftest import SEED_DIR

pytestmark = pytest.mark.integration


def principals() -> dict[str, Principal]:
    return {
        u.username: Principal(f"it-{u.username}", u.username, tuple(sorted(u.groups))) for u in load_users(SEED_DIR)
    }


def test_pivot_leak_exists_raw_and_is_blocked_on_every_backend(adapters: dict[str, GraphBackend]) -> None:
    result = run_pivot_probe(adapters, principals())
    backends = {r["backend"] for r in result["rows"]}
    assert backends == set(adapters)
    for backend in backends:
        alice = next(r for r in result["rows"] if r["backend"] == backend and r["user"] == "alice")
        assert alice["denied_documents_seen_raw"] == ["D-003", "D-004"], backend
        gina = next(r for r in result["rows"] if r["backend"] == backend and r["user"] == "gina")
        assert gina["status"] == "refused", backend
    assert result["summary"]["denied_citations_after_filter"] == 0
