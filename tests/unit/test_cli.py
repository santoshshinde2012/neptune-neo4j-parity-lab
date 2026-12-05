from __future__ import annotations

import argparse

import pytest

from parity_lab.cli import _parse_param, build_parser, main


def test_parser_commands() -> None:
    parser = build_parser()
    args = parser.parse_args(["ask", "--user", "alice", "--question", "Q14", "--param", "field=region"])
    assert args.param == [("field", "region")]
    assert parser.parse_args(["report", "--principals", "static"]).principals == "static"


def test_parse_param() -> None:
    assert _parse_param("n=3") == ("n", 3)
    with pytest.raises(argparse.ArgumentTypeError):
        _parse_param("nokey")


def test_check_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check"]) == 0
    out = capsys.readouterr().out
    assert "Q11  blocked" in out
    assert main(["check", "--engine", "1.4.8.1"]) == 0
    assert "Q06  blocked" in capsys.readouterr().out


def test_backends_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--backends", "gremlin,memory", "backends"]) == 0
    out = capsys.readouterr().out
    assert "* memory" in out and "  neptune-local" in out and "* neo4j " in out


def test_unknown_backend_name_is_a_clean_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--backends", "no-such-engine", "seed"]) == 3
    assert "unknown backend 'no-such-engine'" in capsys.readouterr().err
