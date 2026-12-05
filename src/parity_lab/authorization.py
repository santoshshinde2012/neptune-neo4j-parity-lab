"""Document-level authorization, deny by default. Pure policy: no I/O beyond the access port it is given."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from parity_lab.auth import Principal
from parity_lab.model import Row, citation_document
from parity_lab.ports import DocumentAccessPort


@dataclass(frozen=True)
class Decision:
    allowed: frozenset[str]
    reason: str = ""

    @property
    def denied(self) -> bool:
        return not self.allowed


class DocumentAuthorizer:
    """Decides which documents a principal may draw evidence from, and drops rows that cite anything else."""

    def decide(self, principal: Principal, access: DocumentAccessPort) -> Decision:
        if not principal.groups:
            return Decision(frozenset(), "no_groups")
        docs = frozenset(access.readable_documents(principal.groups))
        if not docs:
            return Decision(frozenset(), "no_readable_documents")
        return Decision(docs)

    @staticmethod
    def filter_rows(rows: Iterable[Row], allowed: frozenset[str]) -> tuple[list[Row], int]:
        """Keep rows whose every citation is in an allowed document. Rows with no citation are dropped too."""
        safe: list[Row] = []
        blocked = 0
        for row in rows:
            if not row.citations or any(citation_document(c) not in allowed for c in row.citations):
                blocked += 1
            else:
                safe.append(row)
        return safe, blocked
