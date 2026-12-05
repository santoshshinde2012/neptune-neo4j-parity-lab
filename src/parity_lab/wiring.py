"""Build the adapters and the service from settings."""

from __future__ import annotations

from parity_lab.adapter.base import GraphAdapter
from parity_lab.adapter.gremlin_adapter import GremlinAdapter
from parity_lab.adapter.neo4j_adapter import Neo4jAdapter, make_driver
from parity_lab.audit import AuditLog
from parity_lab.config import Settings
from parity_lab.questions import QUESTIONS
from parity_lab.service import AskService


def build_adapters(settings: Settings) -> dict[str, GraphAdapter]:
    driver = make_driver(settings)
    db, engine, timeout = settings.neo4j_database, settings.target_engine, settings.query_timeout_seconds
    return {
        "neo4j": Neo4jAdapter(driver, db, "cypher", engine, timeout),
        "neo4j-opencypher": Neo4jAdapter(driver, db, "opencypher", engine, timeout),
        "gremlin": GremlinAdapter(settings.gremlin_url, timeout, settings.gremlin_server_version),
    }


def build_service(settings: Settings, adapters: dict[str, GraphAdapter] | None = None) -> AskService:
    return AskService(adapters or build_adapters(settings), QUESTIONS, AuditLog(settings.audit_path))


def close_all(adapters: dict[str, GraphAdapter]) -> None:
    seen: set[int] = set()
    for adapter in adapters.values():
        if id(adapter) not in seen:
            seen.add(id(adapter))
            adapter.close()
