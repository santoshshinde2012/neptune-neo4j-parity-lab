from __future__ import annotations

from pathlib import Path
from typing import Any

import boto3
import pytest
from botocore.credentials import Credentials
from botocore.stub import Stubber

from parity_lab.backends.neptune_local import ClusterEndpoint, FlociNeptune, build_adapter
from parity_lab.backends.sigv4 import SigV4HandshakeSigner
from parity_lab.config import Settings
from parity_lab.ports import BackendError

CLUSTER = {
    "DBClusterIdentifier": "parity-lab",
    "Status": "available",
    "Endpoint": "localhost",
    "Port": 8182,
    "EngineVersion": "1.5.0.1",
    "IAMDatabaseAuthenticationEnabled": True,
}


@pytest.fixture
def cfg(tmp_path: Path) -> Settings:
    return Settings(_env_file=None, audit_path=tmp_path / "a.jsonl")  # type: ignore[call-arg]


def stubbed() -> tuple[Any, Stubber]:
    client = boto3.client(
        "neptune",
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
        endpoint_url="http://127.0.0.1:1",
    )
    return client, Stubber(client)


def test_endpoint_from_describe(cfg: Settings) -> None:
    client, stub = stubbed()
    stub.add_response("describe_db_clusters", {"DBClusters": [CLUSTER]}, {"DBClusterIdentifier": "parity-lab"})
    with stub:
        ep = FlociNeptune(cfg, client).endpoint()
    assert ep == ClusterEndpoint("localhost", 8182, "1.5.0.1", True)
    assert ep.gremlin_url == "ws://127.0.0.1:8182/gremlin"


def test_missing_cluster_is_a_backend_error(cfg: Settings) -> None:
    client, stub = stubbed()
    stub.add_client_error("describe_db_clusters", service_error_code="DBClusterNotFoundFault", http_status_code=404)
    with stub, pytest.raises(BackendError, match="not available"):
        FlociNeptune(cfg, client).endpoint()


def test_ensure_cluster_creates_cluster_and_writer(cfg: Settings) -> None:
    client, stub = stubbed()
    stub.add_client_error("describe_db_clusters", service_error_code="DBClusterNotFoundFault", http_status_code=404)
    stub.add_response("create_db_cluster", {"DBCluster": {**CLUSTER, "Status": "creating"}})
    stub.add_response("describe_db_clusters", {"DBClusters": [CLUSTER]})
    stub.add_response("describe_db_instances", {"DBInstances": []})
    stub.add_response("create_db_instance", {"DBInstance": {"DBInstanceIdentifier": "parity-lab-writer"}})
    with stub:
        ep = FlociNeptune(cfg, client).ensure_cluster(wait_seconds=1)
    assert ep.port == 8182
    stub.assert_no_pending_responses()


def test_delete_when_nothing_exists(cfg: Settings) -> None:
    client, stub = stubbed()
    stub.add_client_error("describe_db_clusters", service_error_code="DBClusterNotFoundFault", http_status_code=404)
    with stub:
        deleted = FlociNeptune(cfg, client).delete()
    assert deleted is False


def test_sigv4_signer_signs_the_http_form_of_the_url() -> None:
    headers = SigV4HandshakeSigner("ws://127.0.0.1:8182/gremlin", "us-east-1", Credentials("AKIDEXAMPLE", "x"))()
    assert headers["Authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/")
    assert "/us-east-1/neptune-db/aws4_request" in headers["Authorization"]
    assert "X-Amz-Date" in headers


class FakePlane:
    def __init__(self, iam: bool) -> None:
        self.iam = iam
        self.calls = 0

    def endpoint(self) -> ClusterEndpoint:
        self.calls += 1
        return ClusterEndpoint("localhost", 8183, "1.5.0.1", self.iam)


def test_adapter_resolves_the_endpoint_lazily_and_once(cfg: Settings) -> None:
    plane = FakePlane(iam=True)
    adapter = build_adapter(cfg, plane)  # type: ignore[arg-type]
    assert adapter.name == "neptune-local"
    assert plane.calls == 0
    assert "engine 1.5.0.1" in adapter.server_version()
    assert "SigV4" in adapter.server_version()
    assert plane.calls == 1
    adapter.close()


def test_unsigned_when_iam_is_off(cfg: Settings) -> None:
    adapter = build_adapter(cfg, FakePlane(iam=False))  # type: ignore[arg-type]
    assert adapter._headers is not None and adapter._headers() == {}
    assert "no IAM auth" in adapter.server_version()
