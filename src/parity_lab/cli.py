"""Command line entry point. Each command builds what it needs through the composition root (`bootstrap`)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

from pydantic import ValidationError

from parity_lab.audit import AuditLog
from parity_lab.auth import Principal
from parity_lab.backends.registry import BackendRegistry, UnknownBackendName
from parity_lab.bootstrap import Container, build_container
from parity_lab.checker import classify
from parity_lab.config import Settings
from parity_lab.keycloak import SignInError, password_grant
from parity_lab.logs import configure_logging
from parity_lab.metrics import REGISTRY
from parity_lab.model import load_seed, load_users
from parity_lab.params import InvalidParams
from parity_lab.parity import run_parity
from parity_lab.ports import BackendError, QueryNotAvailable
from parity_lab.questions import QUESTIONS
from parity_lab.report import FileReportSink
from parity_lab.service import UnknownBackend, UnknownQuestion


def _parse_param(raw: str) -> tuple[str, Any]:
    key, sep, value = raw.partition("=")
    if not sep:
        raise argparse.ArgumentTypeError("use key=value")
    return key, int(value) if value.isdigit() else value


def _container(settings: Settings) -> Container:
    return build_container(settings)


def cmd_backends(settings: Settings, _: argparse.Namespace) -> int:
    registry = BackendRegistry.discover()
    enabled = set(settings.backend_names)
    for name in registry.names():
        spec = registry.spec(name)
        mark = "*" if name in enabled else " "
        print(f"{mark} {name:<18} {spec.description}")
    print(f"\n* enabled through PARITY_BACKENDS; baseline is {settings.baseline_backend}")
    return 0


def cmd_seed(settings: Settings, _: argparse.Namespace) -> int:
    seed = load_seed(settings.seed_dir)
    container = _container(settings)
    try:
        counts = {}
        for name in container.data_owners:
            backend = container.backends[name]
            backend.load(seed)
            counts[name] = len(backend.readable_documents([g.name for g in seed.groups]))
    finally:
        container.close()
    print(
        json.dumps(
            {
                "seeded": list(counts),
                "documents_visible_to_all_groups": counts,
                "facts": len(seed.facts),
                "passages": len(seed.passages),
            }
        )
    )
    return 0


def cmd_check(settings: Settings, args: argparse.Namespace) -> int:
    engine = args.engine or settings.target_engine
    for q in QUESTIONS.values():
        result = classify(q, engine)
        rules = ",".join(f.rule for f in result.findings) or "-"
        print(f"{q.id}  {result.kind:<8}  {rules:<16}  {q.title}")
    return 0


def _principal_for(container: Container, username: str) -> Principal:
    return container.verifier.verify(password_grant(container.settings, username))


def cmd_ask(settings: Settings, args: argparse.Namespace) -> int:
    container = _container(settings)
    try:
        principal = _principal_for(container, args.user)
        answer = container.service.ask(principal, args.question, args.backend, dict(args.param or []))
    finally:
        container.close()
    print(json.dumps(answer.to_dict(), indent=2))
    return 0


def cmd_report(settings: Settings, args: argparse.Namespace) -> int:
    users = load_users(settings.seed_dir)
    container = _container(settings)
    try:
        if args.principals == "keycloak":
            principals = {u.username: _principal_for(container, u.username) for u in users}
            for u in users:
                if principals[u.username].groups != tuple(sorted(u.groups)):
                    print(f"token groups for {u.username} do not match data/seed/users.json", file=sys.stderr)
                    return 2
        else:
            principals = {
                u.username: Principal(f"static-{u.username}", u.username, tuple(sorted(u.groups))) for u in users
            }
        report = run_parity(
            container.service,
            principals,
            QUESTIONS,
            settings.target_engine,
            args.principals,
            baseline=settings.baseline_backend,
            scopes=container.scopes,
        )
    finally:
        container.close()
    sink = FileReportSink(settings.results_dir, args.stem) if args.stem else container.report_sink
    paths = sink.write(report)
    from prometheus_client import write_to_textfile

    settings.metrics_path.parent.mkdir(parents=True, exist_ok=True)
    write_to_textfile(str(settings.metrics_path), REGISTRY)
    print(json.dumps({"summary": report["summary"], "files": [str(p) for p in paths]}, indent=2))
    return 1 if report["summary"]["cases_differed"] else 0


def _principals(container: Container, mode: str) -> dict[str, Principal]:
    users = load_users(container.settings.seed_dir)
    if mode == "keycloak":
        return {u.username: _principal_for(container, u.username) for u in users}
    return {u.username: Principal(f"static-{u.username}", u.username, tuple(sorted(u.groups))) for u in users}


def cmd_pivot(settings: Settings, args: argparse.Namespace) -> int:
    from parity_lab.pivot import render_table, run_pivot_probe

    container = _container(settings)
    try:
        result = run_pivot_probe(container.backends, _principals(container, args.principals))
    finally:
        container.close()
    settings.results_dir.mkdir(parents=True, exist_ok=True)
    stem = args.stem or "pivot-probe"
    path = settings.results_dir / f"{stem}.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(render_table(result))
    print(json.dumps({"summary": result["summary"], "file": str(path)}))
    leaked = result["summary"]["denied_citations_after_filter"]
    proven = result["summary"]["raw_rows_citing_denied"] > 0
    return 0 if leaked == 0 and proven else 1


def cmd_audit_verify(settings: Settings, _: argparse.Namespace) -> int:
    intact, entries = AuditLog.verify(settings.audit_path)
    print(json.dumps({"path": str(settings.audit_path), "intact": intact, "entries": entries}))
    return 0 if intact else 1


def cmd_serve(settings: Settings, _: argparse.Namespace) -> int:
    import uvicorn

    from parity_lab.api import create_app

    # uvicorn handles SIGINT and SIGTERM: it stops accepting connections, waits up to the graceful timeout for
    # in-flight requests, then runs the app's shutdown, which closes every backend.
    uvicorn.run(
        create_app(lambda: _container(settings)),
        host=settings.api_host,
        port=settings.api_port,
        log_config=None,
        timeout_graceful_shutdown=10,
    )
    return 0


def cmd_config(settings: Settings, _: argparse.Namespace) -> int:
    print(json.dumps(settings.masked(), indent=2, default=str))
    return 0


def cmd_api_smoke(settings: Settings, args: argparse.Namespace) -> int:
    """Call a running API as an allowed user, a user with no groups and with no token, and check the outcomes."""
    import httpx

    base = args.url.rstrip("/")
    failures: list[str] = []

    def show(title: str, response: httpx.Response) -> dict[str, Any]:
        body: dict[str, Any] = response.json()
        print(f"\n## {title}: HTTP {response.status_code}, X-Request-ID {response.headers.get('x-request-id', '-')}")
        if "answers" in body:
            print(f"status: {body['status']}" + (f" ({body['message']})" if body["message"] else ""))
            for a in body["answers"]:
                print(f"  {a['answer']}  <- {', '.join(a['citations'])}")
        else:
            print(json.dumps(body))
        return body

    with httpx.Client(timeout=settings.query_timeout_seconds) as client:
        ready = client.get(f"{base}/readyz")
        show("GET /readyz", ready)
        if ready.status_code != 200:
            failures.append("readyz is not ready")
        payload = {"question_id": args.question, "backend": args.backend}
        for user, expected in ((args.allowed, "answered"), (args.denied, "refused")):
            token = password_grant(settings, user)
            r = client.post(f"{base}/ask", json=payload, headers={"Authorization": f"Bearer {token}"})
            body = show(f"POST /ask {args.question} on {args.backend} as {user} (token not shown)", r)
            if r.status_code != 200 or body.get("status") != expected:
                failures.append(f"{user}: expected {expected}")
        r = client.post(f"{base}/ask", json=payload)
        show("POST /ask with no token", r)
        if r.status_code != 401:
            failures.append("no token: expected 401")
    print("\nsmoke: " + ("PASS" if not failures else "FAIL: " + "; ".join(failures)))
    return 0 if not failures else 1


def cmd_neptune_local(settings: Settings, args: argparse.Namespace) -> int:
    from parity_lab.backends.neptune_local import FlociNeptune

    plane = FlociNeptune(settings)
    if args.action == "up":
        ep = plane.ensure_cluster()
        print(
            json.dumps(
                {
                    "cluster": settings.neptune_local_cluster,
                    "gremlin": ep.gremlin_url,
                    "engine": ep.engine_version,
                    "iam_auth": ep.iam_auth,
                }
            )
        )
    elif args.action == "down":
        print(json.dumps({"cluster": settings.neptune_local_cluster, "deleted": plane.delete()}))
    else:
        ep = plane.endpoint()
        print(
            json.dumps(
                {
                    "cluster": settings.neptune_local_cluster,
                    "status": "available",
                    "gremlin": ep.gremlin_url,
                    "engine": ep.engine_version,
                    "iam_auth": ep.iam_auth,
                }
            )
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="parity", description="Neptune vs Neo4j parity lab")
    parser.add_argument("--backends", help="comma-separated backends to enable (overrides PARITY_BACKENDS)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("backends", help="list the registered backends").set_defaults(func=cmd_backends)
    sub.add_parser("seed", help="load the synthetic graph into every enabled backend").set_defaults(func=cmd_seed)
    check = sub.add_parser("check", help="classify every question against Neptune openCypher limits")
    check.add_argument("--engine", help="Neptune engine version to target, for example 1.4.8.1")
    check.set_defaults(func=cmd_check)
    ask = sub.add_parser("ask", help="ask one question as a demo user (signs in through Keycloak)")
    ask.add_argument("--user", required=True)
    ask.add_argument("--question", required=True)
    ask.add_argument("--backend", default="neo4j", help="a backend name from `parity backends`")
    ask.add_argument("--param", action="append", type=_parse_param, help="override a question parameter, key=value")
    ask.set_defaults(func=cmd_ask)
    report = sub.add_parser("report", help="run the parity matrix and write results/parity-report.{json,md}")
    report.add_argument("--principals", choices=["keycloak", "static"], default="keycloak")
    report.add_argument("--stem", help="file name stem in the results folder (default parity-report)")
    report.set_defaults(func=cmd_report)
    pivot = sub.add_parser("pivot", help="run the retrieval-pivot probe on every enabled backend")
    pivot.add_argument("--principals", choices=["keycloak", "static"], default="keycloak")
    pivot.add_argument("--stem", help="file name stem in the results folder (default pivot-probe)")
    pivot.set_defaults(func=cmd_pivot)
    sub.add_parser("audit-verify", help="check the audit log hash chain").set_defaults(func=cmd_audit_verify)
    sub.add_parser("serve", help="serve the HTTP API on 127.0.0.1").set_defaults(func=cmd_serve)
    sub.add_parser("config", help="print the effective settings, secrets masked").set_defaults(func=cmd_config)
    smoke = sub.add_parser("api-smoke", help="check a running API: allowed user, user with no groups, no token")
    smoke.add_argument("--url", default="http://127.0.0.1:8090")
    smoke.add_argument("--question", default="Q18")
    smoke.add_argument("--backend", default="neo4j")
    smoke.add_argument("--allowed", default="alice")
    smoke.add_argument("--denied", default="gina")
    smoke.set_defaults(func=cmd_api_smoke)
    nl = sub.add_parser("neptune-local", help="manage the Floci Neptune cluster (make up PROFILE=neptune-local)")
    nl.add_argument("action", choices=["up", "down", "status"])
    nl.set_defaults(func=cmd_neptune_local)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = Settings(backends=args.backends) if args.backends else Settings()
    except ValidationError as exc:
        # Only the field names and messages: input values are never echoed, so a secret cannot leak here.
        print("error: invalid settings (environment or .env):", file=sys.stderr)
        for err in exc.errors():
            field = ".".join(str(p) for p in err["loc"]) or "settings"
            print(f"  PARITY_{field.upper()}: {err['msg']}", file=sys.stderr)
        return 2
    configure_logging(settings.log_level)
    try:
        code: int = args.func(settings, args)
    except (UnknownBackend, UnknownQuestion) as exc:
        print(f"error: unknown {exc}; see `parity backends` and `parity check`", file=sys.stderr)
        return 3
    except (BackendError, SignInError, UnknownBackendName, InvalidParams, QueryNotAvailable) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    return code


if __name__ == "__main__":
    sys.exit(main())
