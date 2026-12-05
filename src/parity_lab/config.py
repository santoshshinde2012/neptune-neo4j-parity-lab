"""Settings, read from the environment and an optional .env file (prefix PARITY_)."""

from __future__ import annotations

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PARITY_", env_file=".env", extra="ignore")

    neo4j_uri: str = "bolt://127.0.0.1:27687"
    neo4j_user: str = "neo4j"
    neo4j_password: SecretStr = SecretStr("")
    neo4j_database: str = "neo4j"
    gremlin_url: str = "ws://127.0.0.1:28182/gremlin"
    gremlin_server_version: str = "3.8.1"
    keycloak_url: str = "http://127.0.0.1:28080"
    keycloak_realm: str = "parity"
    keycloak_client_id: str = "parity-cli"
    keycloak_audience: str = "parity-api"
    demo_password: SecretStr = SecretStr("")
    target_engine: str = "1.5.0.1"
    seed_dir: Path = Path("data/seed")
    results_dir: Path = Path("results")
    audit_path: Path = Path("var/audit/audit.jsonl")
    metrics_path: Path = Path("var/metrics.prom")
    log_level: str = "INFO"
    query_timeout_seconds: float = 10.0
    api_host: str = "127.0.0.1"
    api_port: int = 8090
    # Which registered backends to build (comma separated), and which one is the parity baseline.
    backends: str = "neo4j,neo4j-opencypher,gremlin"
    baseline_backend: str = "neo4j"
    # neptune-local: the Floci AWS emulator. The access keys are Floci's fixed dummy values, not secrets.
    floci_url: str = "http://127.0.0.1:24566"
    floci_version: str = "2.6.0"
    neptune_local_cluster: str = "parity-lab"
    neptune_local_region: str = "us-east-1"
    neptune_local_iam_auth: bool = True
    neptune_local_access_key_id: str = "test"
    neptune_local_secret_access_key: SecretStr = SecretStr("test")

    @property
    def backend_names(self) -> list[str]:
        names = [n.strip() for n in self.backends.split(",") if n.strip()]
        if self.baseline_backend not in names:
            names.insert(0, self.baseline_backend)
        return list(dict.fromkeys(names))

    @property
    def issuer(self) -> str:
        return f"{self.keycloak_url.rstrip('/')}/realms/{self.keycloak_realm}"

    @property
    def jwks_url(self) -> str:
        return f"{self.issuer}/protocol/openid-connect/certs"

    @property
    def token_url(self) -> str:
        return f"{self.issuer}/protocol/openid-connect/token"
