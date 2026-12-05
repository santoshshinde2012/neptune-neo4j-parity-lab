"""Ports: the small interfaces the core depends on. Adapters implement them; the core never imports an adapter.

Each port covers one concern, so a consumer depends only on what it uses:

- `GraphQueryPort` runs questions, `DocumentAccessPort` answers "which documents may these groups open",
  `GraphLoaderPort` loads the seed. A graph backend implements all three (`GraphBackend`).
- `AuditPort` records security events, `AskObserver` receives ask outcomes (audit, metrics and logs live behind it).
- `TokenVerifierPort` turns a bearer token into a `Principal`.
- `ReportSink` stores a finished parity report.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from parity_lab.auth import Principal
    from parity_lab.model import Row, Seed
    from parity_lab.questions import Question


class BackendError(Exception):
    """The backend could not run the request (connection, timeout or query error)."""


class QueryNotAvailable(Exception):
    """The question has no form for this backend (for example, blocked on Neptune openCypher)."""


@runtime_checkable
class GraphQueryPort(Protocol):
    name: str

    def supports(self, question: Question) -> bool:
        """True when this backend has a form of the question."""

    def run(self, question: Question, params: Mapping[str, Any]) -> list[Row]:
        """Run the question. `params["docs"]` is always set; no row may cite a document outside it."""

    def server_version(self) -> str:
        """A short engine version string for the report."""


@runtime_checkable
class DocumentAccessPort(Protocol):
    def readable_documents(self, groups: Sequence[str]) -> set[str]:
        """Document IDs any of the groups may open, from the graph's own CAN_READ edges. No groups, no documents."""


@runtime_checkable
class GraphLoaderPort(Protocol):
    def load(self, seed: Seed) -> None:
        """Replace the graph with the seed."""


@runtime_checkable
class Closeable(Protocol):
    def close(self) -> None:
        """Release connections. Safe to call more than once."""


@runtime_checkable
class GraphBackend(GraphQueryPort, DocumentAccessPort, GraphLoaderPort, Closeable, Protocol):
    """Everything a graph engine adapter provides. Consumers should depend on the narrower ports."""


class ReadableGraph(GraphQueryPort, DocumentAccessPort, Protocol):
    """What the ask path needs from a backend: run questions and resolve readable documents."""


@runtime_checkable
class AuditPort(Protocol):
    def record(self, event: str, **fields: Any) -> Any:
        """Append one security event. Fields are IDs only, never tokens or text."""


class AskObserver(Protocol):
    def refused(self, principal: Principal, question: str, backend: str, reason: str) -> None: ...

    def citations_blocked(self, principal: Principal, question: str, backend: str, rows: int) -> None: ...

    def answered(
        self, principal: Principal, question: str, backend: str, status: str, citations: list[str]
    ) -> None: ...

    def token_rejected(self, path: str) -> None: ...

    def timed(self, backend: str) -> Any:
        """A context manager that times one graph query."""


class TokenVerifierPort(Protocol):
    def verify(self, token: str | None) -> Principal: ...


class ReportSink(Protocol):
    def write(self, report: Mapping[str, Any]) -> tuple[Path, ...]: ...
