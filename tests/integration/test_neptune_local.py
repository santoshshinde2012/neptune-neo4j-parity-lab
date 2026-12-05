"""neptune-local specifics. Runs only with `make ... PROFILE=neptune-local`."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import boto3
import pytest
from botocore.config import Config

from parity_lab.audit import AuditLog
from parity_lab.auth import Principal
from parity_lab.backends.neptune_local import FlociNeptune, build_adapter
from parity_lab.backends.registry import BackendRegistry
from parity_lab.config import Settings
from parity_lab.ports import GraphBackend
from tests.conftest import make_service

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def enabled(settings: Settings) -> Settings:
    if "neptune-local" not in settings.backend_names:
        pytest.skip("neptune-local is not enabled; use make up PROFILE=neptune-local")
    return settings


@pytest.fixture(scope="module")
def pair(enabled: Settings) -> Iterator[dict[str, GraphBackend]]:
    registry = BackendRegistry.discover()
    from parity_lab.backends.registry import BackendContext

    ctx = BackendContext(enabled)
    built = registry.build(["gremlin", "neptune-local"], ctx)
    yield built
    for b in built.values():
        b.close()
    ctx.resources.close()


def test_cluster_is_found_through_the_neptune_management_api(enabled: Settings) -> None:
    ep = FlociNeptune(enabled).endpoint()
    assert ep.engine_version == enabled.target_engine
    assert ep.iam_auth is enabled.neptune_local_iam_auth
    assert ep.gremlin_url.startswith("ws://127.0.0.1:")


def test_same_answers_as_gremlin_server(pair: dict[str, GraphBackend], tmp_path: Path) -> None:
    service = make_service(pair, AuditLog(tmp_path / "audit.jsonl"))
    carol = Principal("c", "carol", ("legal",))
    answer = service.ask(carol, "Q04", "neptune-local")
    assert [a[0] for a in answer.answers] == ["High"]
    assert answer.normalized() == service.ask(carol, "Q04", "gremlin").normalized()


def test_pivot_leak_is_blocked_on_neptune_local(pair: dict[str, GraphBackend]) -> None:
    from parity_lab.pivot import run_pivot_probe

    users = {"alice": Principal("a", "alice", ("procurement",)), "gina": Principal("g", "gina", ())}
    result = run_pivot_probe({"neptune-local": pair["neptune-local"]}, users)
    alice = next(r for r in result["rows"] if r["user"] == "alice")
    assert alice["denied_documents_seen_raw"] == ["D-003", "D-004"]
    assert result["summary"]["denied_citations_after_filter"] == 0


def test_unsigned_handshake_still_works_because_floci_does_not_verify(enabled: Settings) -> None:
    """Documents a fidelity gap: real Neptune with IAM auth would reject this connection."""
    adapter = build_adapter(enabled.model_copy(update={"neptune_local_iam_auth": False}))
    adapter._headers = None
    try:
        assert adapter.readable_documents(["legal"])
    finally:
        adapter.close()


def test_the_neptune_data_api_is_not_emulated(enabled: Settings) -> None:
    """Documents a fidelity gap: Floci has no neptunedata endpoint (/status, /openCypher)."""
    ep = FlociNeptune(enabled).endpoint()
    client = boto3.client(
        "neptunedata",
        endpoint_url=enabled.floci_url,
        region_name=enabled.neptune_local_region,
        aws_access_key_id="test",
        aws_secret_access_key="test",
        config=Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 1}),
    )
    with pytest.raises(Exception):  # noqa: B017 - any failure shows the API is absent
        client.execute_open_cypher_query(openCypherQuery="RETURN 1")
    assert ep.port
