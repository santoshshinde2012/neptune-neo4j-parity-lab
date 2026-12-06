"""Settings, read from the environment and an optional .env file (prefix PARITY_).

Values are validated when `Settings()` is built, so a bad environment fails fast with a clear message instead of
failing later inside a query. `parity config` prints the effective settings with secrets masked.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]
_ENGINE = re.compile(r"^\d+\.\d+\.\d+\.\d+$")
_NAME = re.compile(r"^[a-z][a-z0-9-]{0,31}$")


def _check_url(value: str, schemes: tuple[str, ...]) -> str:
    parts = urlsplit(value)
    if parts.scheme not in schemes or not parts.hostname:
        raise ValueError(f"must be a URL with scheme {' or '.join(schemes)} and a host")
    return value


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
    log_level: LogLevel = "INFO"
    query_timeout_seconds: float = Field(default=10.0, gt=0, le=300)
    connect_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    # Retries for idempotent reads and connection set-up. Writes (seeding) are never retried.
    retry_attempts: int = Field(default=3, ge=1, le=10)
    retry_base_delay_seconds: float = Field(default=0.2, ge=0, le=10)
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8090, ge=1, le=65535)
    # Per-subject request budget for POST /ask (0 turns the limiter off). See docs/adr/0012.
    rate_limit_per_minute: int = Field(default=120, ge=0, le=100_000)
    # Optional URL the API uses to fetch Keycloak signing keys when it runs in a container. The token issuer is
    # always derived from keycloak_url, which is the address users sign in through.
    keycloak_internal_url: str | None = None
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

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("neo4j_uri")
    @classmethod
    def _neo4j_uri(cls, value: str) -> str:
        return _check_url(value, ("bolt", "bolt+s", "neo4j", "neo4j+s"))

    @field_validator("gremlin_url")
    @classmethod
    def _gremlin_url(cls, value: str) -> str:
        return _check_url(value, ("ws", "wss"))

    @field_validator("keycloak_url", "floci_url")
    @classmethod
    def _http_url(cls, value: str) -> str:
        return _check_url(value, ("http", "https"))

    @field_validator("keycloak_internal_url")
    @classmethod
    def _internal_url(cls, value: str | None) -> str | None:
        return _check_url(value, ("http", "https")) if value else None

    @field_validator("target_engine")
    @classmethod
    def _engine(cls, value: str) -> str:
        if not _ENGINE.match(value):
            raise ValueError("must look like 1.5.0.1")
        return value

    @field_validator("backends")
    @classmethod
    def _backends(cls, value: str) -> str:
        names = [n.strip() for n in value.split(",") if n.strip()]
        if not names:
            raise ValueError("name at least one backend")
        bad = [n for n in names if not _NAME.match(n)]
        if bad:
            raise ValueError(f"invalid backend names: {', '.join(bad)}")
        return value

    @model_validator(mode="after")
    def _baseline(self) -> Settings:
        if not _NAME.match(self.baseline_backend):
            raise ValueError("baseline_backend is not a valid backend name")
        return self

    def masked(self) -> dict[str, object]:
        """The effective settings with every secret replaced, safe to print."""
        out: dict[str, object] = {}
        for key, value in self.model_dump().items():
            if isinstance(value, SecretStr):
                out[key] = "********" if value.get_secret_value() else ""
            else:
                out[key] = str(value) if isinstance(value, Path) else value
        return out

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
        base = (self.keycloak_internal_url or self.keycloak_url).rstrip("/")
        return f"{base}/realms/{self.keycloak_realm}/protocol/openid-connect/certs"

    @property
    def token_url(self) -> str:
        return f"{self.issuer}/protocol/openid-connect/token"
