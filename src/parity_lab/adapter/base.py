"""The adapter interface every backend implements. Engine-specific query text stays behind it."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from parity_lab.model import Row, Seed
    from parity_lab.questions import Question


class BackendError(Exception):
    """The backend could not run the request (connection, timeout or query error)."""


class QueryNotAvailable(Exception):
    """The question has no form for this backend (for example, blocked on Neptune openCypher)."""


@runtime_checkable
class GraphAdapter(Protocol):
    name: str

    def load(self, seed: Seed) -> None:
        """Replace the graph with the seed."""

    def readable_documents(self, groups: Sequence[str]) -> set[str]:
        """Document IDs that any of the groups may open, from the graph's own CAN_READ edges."""

    def supports(self, question: Question) -> bool:
        """True when this backend has a form of the question."""

    def run(self, question: Question, params: Mapping[str, Any]) -> list[Row]:
        """Run the question with the given parameters (always including `docs`)."""

    def server_version(self) -> str:
        """A short engine version string for the report."""

    def close(self) -> None:
        """Release connections."""
