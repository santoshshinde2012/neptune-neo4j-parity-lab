"""The composition root. The only module that picks concrete classes and wires them together.

The CLI and the API call `build_container`; tests pass their own parts. Nothing else constructs adapters.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from parity_lab.audit import AuditLog
from parity_lab.auth import TokenVerifier
from parity_lab.backends.registry import BackendContext, BackendRegistry, CompareScope, ResourcePool
from parity_lab.config import Settings
from parity_lab.ports import AuditPort, GraphBackend, ReportSink, TokenVerifierPort
from parity_lab.questions import QUESTIONS
from parity_lab.report import FileReportSink
from parity_lab.service import AskService
from parity_lab.telemetry import TelemetryObserver


@dataclass
class Container:
    settings: Settings
    backends: dict[str, GraphBackend]
    service: AskService
    audit: AuditPort
    report_sink: ReportSink
    scopes: Mapping[str, CompareScope] = field(default_factory=dict)
    data_owners: list[str] = field(default_factory=list)
    resources: ResourcePool = field(default_factory=ResourcePool)
    _verifier: TokenVerifierPort | None = None

    @property
    def verifier(self) -> TokenVerifierPort:
        """Built on first use, so commands that never check a token never contact Keycloak."""
        if self._verifier is None:
            self._verifier = TokenVerifier.from_settings(self.settings)
        return self._verifier

    def close(self) -> None:
        for backend in self.backends.values():
            backend.close()
        self.resources.close()


def build_container(
    settings: Settings,
    *,
    registry: BackendRegistry | None = None,
    backend_names: list[str] | None = None,
    verifier: TokenVerifierPort | None = None,
) -> Container:
    registry = registry or BackendRegistry.discover()
    names = backend_names or settings.backend_names
    resources = ResourcePool()
    backends = registry.build(names, BackendContext(settings, resources))
    audit = AuditLog(settings.audit_path)
    service = AskService(backends, QUESTIONS, TelemetryObserver(audit))
    return Container(
        settings=settings,
        backends=backends,
        service=service,
        audit=audit,
        report_sink=FileReportSink(settings.results_dir),
        scopes={n: registry.spec(n).compare for n in names},
        data_owners=[n for n in names if registry.spec(n).owns_data],
        resources=resources,
        _verifier=verifier,
    )
