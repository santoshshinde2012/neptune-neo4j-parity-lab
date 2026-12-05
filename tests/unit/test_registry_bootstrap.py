from __future__ import annotations

from pathlib import Path

import pytest

from parity_lab.backends.memory import MemoryAdapter
from parity_lab.backends.registry import (
    BackendContext,
    BackendRegistry,
    BackendSpec,
    ResourcePool,
    UnknownBackendName,
)
from parity_lab.bootstrap import build_container
from parity_lab.config import Settings
from parity_lab.ports import GraphBackend

BUILT_INS = {"neo4j", "neo4j-opencypher", "gremlin", "neptune-local", "memory"}


def settings(tmp_path: Path, **extra: str) -> Settings:
    return Settings(_env_file=None, audit_path=tmp_path / "audit.jsonl", results_dir=tmp_path, **extra)  # type: ignore[call-arg]


def test_discovery_finds_every_built_in_backend() -> None:
    registry = BackendRegistry.discover()
    assert set(registry.names()) == BUILT_INS
    assert registry.spec("neo4j-opencypher").compare == "rewrite"
    assert registry.spec("neo4j-opencypher").owns_data is False
    assert registry.spec("neptune-local").owns_data is True


def test_unknown_and_duplicate_names() -> None:
    registry = BackendRegistry()
    with pytest.raises(UnknownBackendName):
        registry.spec("nope")
    spec = BackendSpec("x", lambda ctx: MemoryAdapter(), "x")
    registry.register(spec)
    with pytest.raises(ValueError):
        registry.register(spec)


def test_resource_pool_shares_and_closes_once() -> None:
    pool = ResourcePool()
    made: list[int] = []
    closed: list[int] = []
    first = pool.get("k", lambda: made.append(1) or len(made), closed.append)
    second = pool.get("k", lambda: made.append(1) or len(made), closed.append)
    assert first == second == 1
    pool.close()
    pool.close()
    assert closed == [1]


def test_settings_backend_names_always_include_the_baseline(tmp_path: Path) -> None:
    s = settings(tmp_path, backends="gremlin, memory ,gremlin", baseline_backend="neo4j")
    assert s.backend_names == ["neo4j", "gremlin", "memory"]


def test_a_new_backend_plugs_in_without_core_changes(tmp_path: Path) -> None:
    """Open/closed: register a brand-new engine and the composition root, service and parity runner use it as is."""

    class Renamed(MemoryAdapter):
        def __init__(self) -> None:
            super().__init__()
            self.name = "toy"

    def toy(ctx: BackendContext) -> GraphBackend:
        from parity_lab.model import load_seed

        adapter = Renamed()
        adapter.load(load_seed(ctx.settings.seed_dir))
        return adapter

    registry = BackendRegistry([BackendRegistry.discover().spec("memory"), BackendSpec("toy", toy, "test engine")])
    container = build_container(
        settings(tmp_path, baseline_backend="memory"),
        registry=registry,
        backend_names=["memory", "toy"],
    )
    assert container.service.backends == ["memory", "toy"]
    assert container.data_owners == ["memory", "toy"]
    from parity_lab.auth import Principal

    bob = Principal("s", "bob", ("risk",))
    assert (
        container.service.ask(bob, "Q04", "toy").normalized()
        == container.service.ask(bob, "Q04", "memory").normalized()
    )
    container.close()
