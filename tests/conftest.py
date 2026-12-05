from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from parity_lab.audit import AuditLog
from parity_lab.model import Row, Seed, load_seed
from parity_lab.questions import Question

ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = ROOT / "data" / "seed"


@pytest.fixture(scope="session")
def seed() -> Seed:
    return load_seed(SEED_DIR)


@pytest.fixture
def audit(tmp_path: Path) -> AuditLog:
    return AuditLog(tmp_path / "audit.jsonl")


class FakeAdapter:
    """An in-memory backend: returns canned rows and a fixed group to document map."""

    def __init__(self, name: str, reads: Mapping[str, set[str]], rows: Sequence[Row], supported: bool = True) -> None:
        self.name = name
        self._reads = reads
        self._rows = list(rows)
        self._supported = supported
        self.last_params: dict[str, Any] | None = None

    def load(self, seed: Seed) -> None:  # pragma: no cover - not used
        pass

    def readable_documents(self, groups: Sequence[str]) -> set[str]:
        return set().union(*(self._reads.get(g, set()) for g in groups)) if groups else set()

    def supports(self, question: Question) -> bool:
        return self._supported

    def run(self, question: Question, params: Mapping[str, Any]) -> list[Row]:
        self.last_params = dict(params)
        return list(self._rows)

    def server_version(self) -> str:
        return f"fake {self.name}"

    def close(self) -> None:
        pass
