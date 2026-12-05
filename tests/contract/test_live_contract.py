"""Every live backend passes the same contract. Needs `make up` (and `make up PROFILE=neptune-local` for that one)."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest

from parity_lab.backends.registry import BackendContext, BackendRegistry
from parity_lab.config import Settings
from parity_lab.model import Seed
from parity_lab.ports import GraphBackend
from tests.contract.contract import BackendContract

pytestmark = pytest.mark.integration

LIVE = ["neo4j", "neo4j-opencypher", "gremlin", "neptune-local"]


@pytest.fixture(scope="module")
def registry() -> BackendRegistry:
    return BackendRegistry.discover()


@pytest.fixture(scope="module", params=LIVE)
def name(request: pytest.FixtureRequest, settings: Settings) -> str:
    backend: str = request.param
    if backend == "neptune-local" and backend not in settings.backend_names:
        pytest.skip("neptune-local is not enabled; use make up PROFILE=neptune-local")
    return backend


@pytest.fixture(scope="module")
def backend(name: str, registry: BackendRegistry, settings: Settings, seed: Seed) -> Iterator[GraphBackend]:
    context = BackendContext(settings)
    spec = registry.spec(name)
    instance = spec.factory(context)
    if spec.owns_data:
        instance.load(seed)
    yield instance
    instance.close()
    context.resources.close()


@pytest.fixture
def fresh_backend(name: str, registry: BackendRegistry, settings: Settings) -> Iterator[Callable[[], GraphBackend]]:
    contexts: list[BackendContext] = []

    def make() -> GraphBackend:
        contexts.append(BackendContext(settings))
        return registry.spec(name).factory(contexts[-1])

    yield make
    for context in contexts:
        context.resources.close()


class TestLiveBackendContract(BackendContract):
    """Inherits every contract test; the fixtures above supply each live backend in turn."""
