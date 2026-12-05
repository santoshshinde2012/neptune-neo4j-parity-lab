"""The in-memory reference backend passes the contract with no Docker."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from parity_lab.backends.memory import MemoryAdapter
from parity_lab.model import Seed
from parity_lab.ports import GraphBackend
from tests.contract.contract import BackendContract


class TestMemoryBackendContract(BackendContract):
    @pytest.fixture
    def backend(self, seed: Seed) -> GraphBackend:
        adapter = MemoryAdapter()
        adapter.load(seed)
        return adapter

    @pytest.fixture
    def fresh_backend(self) -> Callable[[], GraphBackend]:
        return MemoryAdapter
