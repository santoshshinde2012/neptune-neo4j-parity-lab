"""A static checker for Cypher that Amazon Neptune Database's openCypher does not accept.

The rules come from the AWS pages "openCypher specification compliance in Amazon Neptune", "Neptune compatibility
with Neo4j", "Rewriting Cypher queries to run in openCypher on Neptune" and "openCypher extensions in Amazon
Neptune". Last reviewed against the docs on 2026-12-05 (engine 1.5.0.1). It is a lint, not a parser: it can miss
cases and it cannot prove a query runs on Neptune. Only a real Neptune cluster can do that.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from parity_lab.questions import Question

COMPLIANCE_URL = "https://docs.aws.amazon.com/neptune/latest/userguide/feature-opencypher-compliance.html"
COMPAT_URL = "https://docs.aws.amazon.com/neptune/latest/userguide/migration-compatibility.html"
REWRITES_URL = "https://docs.aws.amazon.com/neptune/latest/userguide/migration-opencypher-rewrites.html"
EXTENSIONS_URL = "https://docs.aws.amazon.com/neptune/latest/userguide/access-graph-opencypher-extensions.html"

Kind = Literal["portable", "rewrite", "blocked"]

_KEYWORDS = frozenset(
    {
        "in",
        "as",
        "return",
        "with",
        "and",
        "or",
        "xor",
        "not",
        "where",
        "unwind",
        "case",
        "when",
        "then",
        "else",
        "match",
        "by",
        "distinct",
        "end",
        "is",
        "null",
        "contains",
        "set",
        "create",
        "merge",
        "delete",
        "remove",
    }
)


@dataclass(frozen=True)
class Finding:
    rule: str
    message: str
    fix: str
    source: str


@dataclass(frozen=True)
class Rule:
    id: str
    message: str
    fix: str
    source: str
    test: Callable[[str], bool]
    min_engine_fixed: tuple[int, ...] | None = None


@dataclass(frozen=True)
class Classification:
    kind: Kind
    findings: tuple[Finding, ...]
    rewrite_findings: tuple[Finding, ...] = ()


def engine_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def strip_literals(cypher: str) -> str:
    """Drop comments and replace string literals with '' so rules only see code."""
    out = re.sub(r"/\*.*?\*/", " ", cypher, flags=re.S)
    out = re.sub(r"//[^\n]*", " ", out)
    out = re.sub(r"'(?:[^'\\]|\\.)*'", "''", out)
    out = re.sub(r'"(?:[^"\\]|\\.)*"', "''", out)
    return out


def _search(pattern: str) -> Callable[[str], bool]:
    compiled = re.compile(pattern, re.I)
    return lambda code: bool(compiled.search(code))


def _dynamic_property(code: str) -> bool:
    for match in re.finditer(r"\b([A-Za-z_]\w*)\s*\[\s*(\$\w+|'')", code):
        if match.group(1).lower() not in _KEYWORDS:
            return True
    return False


def _write_union(code: str) -> bool:
    return bool(re.search(r"\bUNION\b", code, re.I)) and bool(
        re.search(r"\b(CREATE|MERGE|SET|DELETE|REMOVE)\b", code, re.I)
    )


_SCOPE_CLAUSE = re.compile(r"\bCALL\s*\([^)]*\)\s*\{", re.I)
_OPTIONAL_CALL = re.compile(r"\bOPTIONAL\s+CALL\b", re.I)
_CALL_BLOCK = re.compile(r"\bCALL\s*\{", re.I)
_WRITE_CLAUSE = re.compile(r"\b(CREATE|MERGE|SET|DELETE|REMOVE)\b", re.I)


def _call_block_bodies(code: str) -> list[str]:
    """The text inside each `CALL { ... }` block, found by matching braces."""
    bodies = []
    for match in _CALL_BLOCK.finditer(code):
        depth = 1
        for end in range(match.end(), len(code)):
            depth += {"{": 1, "}": -1}.get(code[end], 0)
            if depth == 0:
                bodies.append(code[match.end() : end])
                break
    return bodies


def _unsupported_call_subquery(code: str) -> bool:
    """Neptune runs `CALL { WITH x ... }` but not the scope clause, OPTIONAL CALL or writes inside."""
    if _SCOPE_CLAUSE.search(code) or _OPTIONAL_CALL.search(code):
        return True
    return any(_WRITE_CLAUSE.search(body) for body in _call_block_bodies(code))


def _dynamic_skip_limit(code: str) -> bool:
    return bool(re.search(r"\b(SKIP|LIMIT)\s+(?!\d+\b|\$\w+\b(?!\s*[-+*/(]))", code, re.I))


RULES: tuple[Rule, ...] = (
    Rule(
        "NEP001",
        "CALL of a procedure is not supported (only Neptune's own neptune.read() is)",
        "Rewrite without the procedure, or move it to app code",
        COMPLIANCE_URL,
        _search(r"\bCALL\s+(?!neptune\.)[A-Za-z_][\w.]*\s*\("),
    ),
    Rule(
        "NEP002",
        "Neptune CALL subqueries are read-only and take no scope clause or OPTIONAL",
        "Import variables with a leading WITH inside CALL { WITH x ... }, or flatten with MATCH, WITH and UNWIND",
        EXTENSIONS_URL,
        _unsupported_call_subquery,
    ),
    Rule(
        "NEP003",
        "APOC and GDS procedures or functions are not available",
        "Rewrite in openCypher, Gremlin or app code",
        COMPAT_URL,
        _search(r"\b(apoc|gds)\.\w"),
    ),
    Rule(
        "NEP004",
        "shortestPath() and allShortestPaths() are not supported",
        "Use a Gremlin repeat() path search, or a later Neptune Analytics phase",
        COMPLIANCE_URL,
        _search(r"\b(allShortestPaths|shortestPath)\s*\("),
    ),
    Rule(
        "NEP005",
        "MANDATORY MATCH is not supported",
        "Use MATCH and check for missing rows in the app",
        COMPLIANCE_URL,
        _search(r"\bMANDATORY\s+MATCH\b"),
    ),
    Rule(
        "NEP006",
        "LOAD CSV is not supported",
        "Use the Neptune bulk loader from S3, or load from app code",
        COMPAT_URL,
        _search(r"\bLOAD\s+CSV\b"),
    ),
    Rule(
        "NEP007",
        "The ^ exponent operator is not supported",
        "Compute the power in the app",
        COMPLIANCE_URL,
        _search(r"\^"),
    ),
    Rule(
        "NEP008",
        "SKIP and LIMIT must be a literal or a plain parameter",
        "Compute the number in the app first",
        COMPLIANCE_URL,
        _dynamic_skip_limit,
    ),
    Rule(
        "NEP009",
        "Date, Duration and other temporal types are not supported",
        "Store ISO 8601 strings or epoch numbers and compare those",
        REWRITES_URL,
        _search(r"\b(date|duration|localdatetime|localtime|time)(\.\w+)?\s*\("),
    ),
    Rule(
        "NEP010",
        "Dynamic property access with [] is not supported",
        "Use CASE over an allowlist of keys",
        COMPLIANCE_URL,
        _dynamic_property,
    ),
    Rule(
        "NEP011",
        "EXISTS, COUNT and COLLECT subqueries are outside openCypher 9 and not documented for Neptune",
        "Use a pattern match with WITH and collect()",
        COMPLIANCE_URL,
        _search(r"\b(EXISTS|COUNT|COLLECT)\s*\{"),
    ),
    Rule(
        "NEP012",
        "UNION is supported for reads only",
        "Split the write into separate queries",
        COMPLIANCE_URL,
        _write_union,
    ),
    Rule(
        "NEP013",
        "all(), any(), none() and single() need engine 1.5.0.0 or later",
        "Use size() over a list comprehension, or upgrade the engine",
        REWRITES_URL,
        _search(r"\b(all|any|none|single)\s*\("),
        min_engine_fixed=(1, 5, 0, 0),
    ),
    Rule(
        "NEP014",
        "Neo4j-only functions such as elementId() and vector.similarity.*() are not available",
        "Use your own string IDs, and do vector work outside Neptune Database",
        COMPAT_URL,
        _search(r"\b(elementId|vector\.similarity\.\w+)\s*\("),
    ),
    Rule(
        "NEP015",
        "The SEARCH clause (Neo4j full-text and vector search, Cypher 25) is not in Neptune's clause list",
        "Use a CONTAINS filter, or OpenSearch full-text search for ranked results",
        COMPLIANCE_URL,
        _search(r"\bSEARCH\s+[A-Za-z_]\w*\s+IN\s*\("),
    ),
)


def check(cypher: str, target_engine: str) -> tuple[Finding, ...]:
    code = strip_literals(cypher)
    engine = engine_tuple(target_engine)
    findings = []
    for rule in RULES:
        if rule.min_engine_fixed is not None and engine >= rule.min_engine_fixed:
            continue
        if rule.test(code):
            findings.append(Finding(rule.id, rule.message, rule.fix, rule.source))
    return tuple(findings)


def classify(question: Question, target_engine: str) -> Classification:
    findings = check(question.cypher, target_engine)
    if not findings:
        return Classification("portable", findings)
    if question.opencypher is None:
        return Classification("blocked", findings)
    rewrite_findings = check(question.opencypher, target_engine)
    kind: Kind = "blocked" if rewrite_findings else "rewrite"
    return Classification(kind, findings, rewrite_findings)


def neptune_text(question: Question, target_engine: str) -> str | None:
    """The openCypher text to use on a Neptune-style backend, or None when there is no portable form."""
    result = classify(question, target_engine)
    if result.kind == "portable":
        return question.cypher
    if result.kind == "rewrite":
        return question.opencypher
    return None
