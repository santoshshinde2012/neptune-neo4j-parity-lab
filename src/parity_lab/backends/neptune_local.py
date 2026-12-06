"""`neptune-local`: a Neptune-shaped backend on the Floci AWS emulator (free, MIT licensed).

Floci serves the Neptune management API (CreateDBCluster, DescribeDBClusters and so on) on its AWS endpoint and
backs each cluster with a real Gremlin Server container behind a TCP proxy. This backend uses the boto3 `neptune`
client to find the cluster endpoint, as an app would on AWS, then speaks Gremlin to it with a SigV4-signed handshake.

Floci does not check the signature, serve the Neptune data API (`neptunedata`: /status, /openCypher, /gremlin over
HTTP) or terminate TLS. See docs/local-neptune-options.md.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import boto3
from botocore.config import Config
from botocore.credentials import Credentials
from botocore.exceptions import BotoCoreError, ClientError

from parity_lab.backends.gremlin import GremlinAdapter
from parity_lab.backends.registry import BackendContext, BackendSpec
from parity_lab.backends.sigv4 import SigV4HandshakeSigner
from parity_lab.config import Settings
from parity_lab.ports import BackendError


@dataclass(frozen=True)
class ClusterEndpoint:
    host: str
    port: int
    engine_version: str
    iam_auth: bool

    @property
    def gremlin_url(self) -> str:
        # Floci reports "localhost"; the compose file publishes the proxy ports on 127.0.0.1 only.
        host = "127.0.0.1" if self.host == "localhost" else self.host
        return f"ws://{host}:{self.port}/gremlin"


class FlociNeptune:
    """The Neptune management API on Floci, through the standard boto3 `neptune` client."""

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self._settings = settings
        self._cluster = settings.neptune_local_cluster
        self._client = client or boto3.client(
            "neptune",
            endpoint_url=settings.floci_url,
            region_name=settings.neptune_local_region,
            aws_access_key_id=settings.neptune_local_access_key_id,
            aws_secret_access_key=settings.neptune_local_secret_access_key.get_secret_value(),
            config=Config(connect_timeout=5, read_timeout=30, retries={"max_attempts": 2}),
        )

    def _describe(self) -> dict[str, Any] | None:
        try:
            clusters = self._client.describe_db_clusters(DBClusterIdentifier=self._cluster)["DBClusters"]
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "DBClusterNotFoundFault":
                return None
            raise BackendError(
                f"neptune-local control plane error: {exc.response.get('Error', {}).get('Code')}"
            ) from exc
        except BotoCoreError as exc:
            raise BackendError(
                "neptune-local control plane (Floci) is not reachable; run make up PROFILE=neptune-local"
            ) from exc
        return clusters[0] if clusters else None

    @staticmethod
    def _endpoint(cluster: dict[str, Any]) -> ClusterEndpoint:
        return ClusterEndpoint(
            host=str(cluster["Endpoint"]),
            port=int(cluster["Port"]),
            engine_version=str(cluster.get("EngineVersion", "")),
            iam_auth=bool(cluster.get("IAMDatabaseAuthenticationEnabled", False)),
        )

    def endpoint(self) -> ClusterEndpoint:
        cluster = self._describe()
        if cluster is None or cluster.get("Status") != "available":
            raise BackendError("neptune-local cluster is not available; run make up PROFILE=neptune-local")
        return self._endpoint(cluster)

    def ensure_cluster(self, wait_seconds: float = 240) -> ClusterEndpoint:
        """Create the cluster and its writer instance if missing, then wait until both are available."""
        s = self._settings
        if self._describe() is None:
            try:
                self._client.create_db_cluster(
                    DBClusterIdentifier=self._cluster,
                    Engine="neptune",
                    EngineVersion=s.target_engine,
                    EnableIAMDatabaseAuthentication=s.neptune_local_iam_auth,
                    StorageEncrypted=True,
                    Tags=[{"Key": "project", "Value": "neptune-neo4j-parity-lab"}],
                )
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code")
                if code != "DBClusterAlreadyExistsFault":
                    raise BackendError(f"neptune-local create failed: {code}") from exc
        deadline = time.monotonic() + wait_seconds
        while True:
            cluster = self._describe()
            if cluster is not None and cluster.get("Status") == "available":
                break
            if time.monotonic() > deadline:
                raise BackendError("neptune-local cluster did not become available in time")
            time.sleep(2)
        instance = f"{self._cluster}-writer"
        instances = self._client.describe_db_instances()["DBInstances"]
        if not any(i["DBInstanceIdentifier"] == instance for i in instances):
            self._client.create_db_instance(
                DBInstanceIdentifier=instance,
                DBClusterIdentifier=self._cluster,
                DBInstanceClass="db.t4g.medium",
                Engine="neptune",
            )
        return self._endpoint(cluster)

    def delete(self) -> bool:
        """Delete the writer instance and the cluster. Returns False when there was nothing to delete."""
        if self._describe() is None:
            return False
        instance = f"{self._cluster}-writer"
        for i in self._client.describe_db_instances()["DBInstances"]:
            if i["DBInstanceIdentifier"] == instance:
                self._client.delete_db_instance(DBInstanceIdentifier=instance, SkipFinalSnapshot=True)
        self._client.delete_db_cluster(DBClusterIdentifier=self._cluster, SkipFinalSnapshot=True)
        return True


def build_adapter(settings: Settings, control_plane: FlociNeptune | None = None) -> GremlinAdapter:
    plane = control_plane or FlociNeptune(settings)
    state: dict[str, ClusterEndpoint] = {}

    def endpoint() -> ClusterEndpoint:
        if "ep" not in state:
            state["ep"] = plane.endpoint()
        return state["ep"]

    credentials = Credentials(
        settings.neptune_local_access_key_id, settings.neptune_local_secret_access_key.get_secret_value()
    )

    def headers() -> dict[str, str]:
        ep = endpoint()
        if not ep.iam_auth:
            return {}
        return SigV4HandshakeSigner(ep.gremlin_url, settings.neptune_local_region, credentials)()

    def version() -> str:
        ep = endpoint()
        auth = "SigV4-signed handshake, not verified" if ep.iam_auth else "no IAM auth"
        return (
            f"Floci {settings.floci_version} Neptune emulation, engine {ep.engine_version}, "
            f"Gremlin Server {settings.gremlin_server_version} behind the Floci proxy ({auth})"
        )

    return GremlinAdapter(
        lambda: endpoint().gremlin_url,
        settings.query_timeout_seconds,
        version,
        name="neptune-local",
        headers=headers,
        retry_attempts=settings.retry_attempts,
        retry_base_delay=settings.retry_base_delay_seconds,
    )


def _factory(ctx: BackendContext) -> GremlinAdapter:
    return build_adapter(ctx.settings)


SPEC = BackendSpec(
    name="neptune-local",
    factory=_factory,
    description="Floci Neptune emulation: Neptune management API plus a Gremlin Server behind a SigV4 proxy",
)
