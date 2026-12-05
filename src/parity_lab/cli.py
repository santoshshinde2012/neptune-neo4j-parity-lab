"""Command line entry point: seed, check, ask, report, audit-verify and serve."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

from parity_lab.adapter.base import BackendError
from parity_lab.audit import AuditLog
from parity_lab.auth import Principal, TokenVerifier
from parity_lab.checker import classify
from parity_lab.config import Settings
from parity_lab.keycloak import SignInError, password_grant
from parity_lab.logs import configure_logging
from parity_lab.metrics import REGISTRY
from parity_lab.model import load_seed, load_users
from parity_lab.questions import QUESTIONS
from parity_lab.report import run_parity, write_report
from parity_lab.wiring import build_adapters, build_service, close_all


def _parse_param(raw: str) -> tuple[str, Any]:
    key, sep, value = raw.partition("=")
    if not sep:
        raise argparse.ArgumentTypeError("use key=value")
    return key, int(value) if value.isdigit() else value


def cmd_seed(settings: Settings, _: argparse.Namespace) -> int:
    seed = load_seed(settings.seed_dir)
    adapters = build_adapters(settings)
    try:
        adapters["neo4j"].load(seed)
        adapters["gremlin"].load(seed)
        counts = {
            name: len(adapters[name].readable_documents([g.name for g in seed.groups])) for name in ("neo4j", "gremlin")
        }
    finally:
        close_all(adapters)
    print(
        json.dumps(
            {
                "seeded": ["neo4j", "gremlin"],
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


def _principal_for(settings: Settings, verifier: TokenVerifier, username: str) -> Principal:
    return verifier.verify(password_grant(settings, username))


def cmd_ask(settings: Settings, args: argparse.Namespace) -> int:
    verifier = TokenVerifier.from_settings(settings)
    service = build_service(settings)
    try:
        principal = _principal_for(settings, verifier, args.user)
        answer = service.ask(principal, args.question, args.backend, dict(args.param or []))
    finally:
        close_all({b: service.adapter(b) for b in service.backends})
    print(json.dumps(answer.to_dict(), indent=2))
    return 0


def cmd_report(settings: Settings, args: argparse.Namespace) -> int:
    users = load_users(settings.seed_dir)
    if args.principals == "keycloak":
        verifier = TokenVerifier.from_settings(settings)
        principals = {u.username: _principal_for(settings, verifier, u.username) for u in users}
        for u in users:
            if principals[u.username].groups != tuple(sorted(u.groups)):
                print(f"token groups for {u.username} do not match data/seed/users.json", file=sys.stderr)
                return 2
    else:
        principals = {u.username: Principal(f"static-{u.username}", u.username, tuple(sorted(u.groups))) for u in users}
    service = build_service(settings)
    try:
        report = run_parity(service, principals, QUESTIONS, settings.target_engine, args.principals)
    finally:
        close_all({b: service.adapter(b) for b in service.backends})
    json_path, md_path = write_report(report, settings.results_dir)
    from prometheus_client import write_to_textfile

    settings.metrics_path.parent.mkdir(parents=True, exist_ok=True)
    write_to_textfile(str(settings.metrics_path), REGISTRY)
    print(json.dumps({"summary": report["summary"], "json": str(json_path), "markdown": str(md_path)}, indent=2))
    return 1 if report["summary"]["cases_differed"] else 0


def cmd_audit_verify(settings: Settings, _: argparse.Namespace) -> int:
    intact, entries = AuditLog.verify(settings.audit_path)
    print(json.dumps({"path": str(settings.audit_path), "intact": intact, "entries": entries}))
    return 0 if intact else 1


def cmd_serve(settings: Settings, _: argparse.Namespace) -> int:
    import uvicorn

    from parity_lab.api import create_app

    uvicorn.run(create_app(settings), host=settings.api_host, port=settings.api_port, log_config=None)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="parity", description="Neptune vs Neo4j parity lab")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="load the synthetic graph into Neo4j and Gremlin Server").set_defaults(func=cmd_seed)
    check = sub.add_parser("check", help="classify every question against Neptune openCypher limits")
    check.add_argument("--engine", help="Neptune engine version to target, for example 1.4.8.1")
    check.set_defaults(func=cmd_check)
    ask = sub.add_parser("ask", help="ask one question as a demo user (signs in through Keycloak)")
    ask.add_argument("--user", required=True)
    ask.add_argument("--question", required=True)
    ask.add_argument("--backend", default="neo4j", choices=["neo4j", "neo4j-opencypher", "gremlin"])
    ask.add_argument("--param", action="append", type=_parse_param, help="override a question parameter, key=value")
    ask.set_defaults(func=cmd_ask)
    report = sub.add_parser("report", help="run the parity matrix and write results/parity-report.{json,md}")
    report.add_argument("--principals", choices=["keycloak", "static"], default="keycloak")
    report.set_defaults(func=cmd_report)
    sub.add_parser("audit-verify", help="check the audit log hash chain").set_defaults(func=cmd_audit_verify)
    sub.add_parser("serve", help="serve the HTTP API on 127.0.0.1").set_defaults(func=cmd_serve)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings()
    configure_logging(settings.log_level)
    try:
        code: int = args.func(settings, args)
    except (BackendError, SignInError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    return code


if __name__ == "__main__":
    sys.exit(main())
