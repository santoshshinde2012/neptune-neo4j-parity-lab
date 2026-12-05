"""Question parameter validation. Callers may override declared parameters only; `docs` is never theirs to set."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from parity_lab.questions import Question

MAX_STRING = 200


class InvalidParams(ValueError):
    pass


def build_params(question: Question, overrides: Mapping[str, Any] | None) -> dict[str, Any]:
    params = dict(question.params)
    for key, value in (overrides or {}).items():
        if key == "docs" or key not in question.params:
            raise InvalidParams(f"parameter {key!r} is not allowed for {question.id}")
        default = question.params[key]
        if isinstance(default, int) and isinstance(value, str) and value.isdigit():
            value = int(value)
        if type(value) is not type(default):
            raise InvalidParams(f"parameter {key!r} must be {type(default).__name__}")
        if isinstance(value, str) and len(value) > MAX_STRING:
            raise InvalidParams(f"parameter {key!r} is too long")
        if key in question.choices and value not in question.choices[key]:
            raise InvalidParams(f"parameter {key!r} must be one of {list(question.choices[key])}")
        params[key] = value
    return params
