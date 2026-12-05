"""The backend registry: the one place that knows which engines exist.

Backends are discovered from the `parity_lab.backends` entry point group. Each entry point names a `BackendSpec`.
A new engine is a new module plus one entry point line; the core (service, parity runner, CLI, API) is not edited.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from typing import Any, Literal, TypeVar

from parity_lab.config import Settings
from parity_lab.ports import GraphBackend

ENTRY_POINT_GROUP = "parity_lab.backends"
CompareScope = Literal["all", "rewrite"]
T = TypeVar("T")


class UnknownBackendName(LookupError):
    pass


class ResourcePool:
    """Shares expensive clients (such as one Neo4j driver) between backends and closes each exactly once."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[Any, Callable[[Any], None]]] = {}

    def get(self, key: str, create: Callable[[], T], close: Callable[[T], None]) -> T:
        if key not in self._items:
            self._items[key] = (create(), close)
        value: T = self._items[key][0]
        return value

    def close(self) -> None:
        items, self._items = self._items, {}
        for value, closer in items.values():
            closer(value)


@dataclass(frozen=True)
class BackendContext:
    settings: Settings
    resources: ResourcePool = field(default_factory=ResourcePool)


@dataclass(frozen=True)
class BackendSpec:
    """How to build one backend, plus what the parity runner and seeder need to know about it."""

    name: str
    factory: Callable[[BackendContext], GraphBackend]
    description: str
    owns_data: bool = True
    """False when the backend reads another backend's store (it is not seeded on its own)."""
    compare: CompareScope = "all"
    """Which questions the parity runner compares on this backend: all, or only those that need a rewrite."""


class BackendRegistry:
    def __init__(self, specs: Iterable[BackendSpec] = ()) -> None:
        self._specs: dict[str, BackendSpec] = {}
        for spec in specs:
            self.register(spec)

    def register(self, spec: BackendSpec) -> None:
        if spec.name in self._specs:
            raise ValueError(f"backend {spec.name!r} is registered twice")
        self._specs[spec.name] = spec

    def names(self) -> list[str]:
        return sorted(self._specs)

    def spec(self, name: str) -> BackendSpec:
        try:
            return self._specs[name]
        except KeyError:
            raise UnknownBackendName(f"unknown backend {name!r}; known: {', '.join(self.names())}") from None

    def build(self, names: Iterable[str], context: BackendContext) -> dict[str, GraphBackend]:
        return {name: self.spec(name).factory(context) for name in names}

    @classmethod
    def discover(cls, group: str = ENTRY_POINT_GROUP) -> BackendRegistry:
        specs = []
        for ep in entry_points(group=group):
            spec = ep.load()
            if not isinstance(spec, BackendSpec):
                raise TypeError(f"entry point {ep.name!r} must point at a BackendSpec")
            if spec.name != ep.name:
                raise ValueError(f"entry point {ep.name!r} names backend {spec.name!r}")
            specs.append(spec)
        return cls(specs)
