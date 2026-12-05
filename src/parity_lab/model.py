"""The one data model both engines load: groups, documents, passages, entities, communities and facts."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Row:
    """One result row from any backend: an answer and the passage IDs that support it."""

    answer: str
    citations: tuple[str, ...]


@dataclass(frozen=True)
class Group:
    id: str
    name: str


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    owner: str
    region: str
    reviewed: str
    groups: tuple[str, ...]


@dataclass(frozen=True)
class Passage:
    id: str
    doc: str
    page: int
    text: str
    embedding: tuple[float, ...]


@dataclass(frozen=True)
class Entity:
    id: str
    name: str
    kind: str


@dataclass(frozen=True)
class Community:
    id: str
    name: str
    members: tuple[str, ...]


@dataclass(frozen=True)
class Fact:
    id: str
    type: str
    source: str
    target: str
    passage: str
    doc: str


@dataclass(frozen=True)
class Seed:
    groups: tuple[Group, ...]
    documents: tuple[Document, ...]
    passages: tuple[Passage, ...]
    entities: tuple[Entity, ...]
    communities: tuple[Community, ...]
    facts: tuple[Fact, ...]

    def mentions(self) -> list[tuple[str, str]]:
        """Passage to entity mentions, derived from the facts each passage supports."""
        pairs = {(f.passage, e) for f in self.facts for e in (f.source, f.target)}
        return sorted(pairs)

    def group_reads(self) -> list[tuple[str, str]]:
        by_name = {g.name: g.id for g in self.groups}
        return sorted((by_name[name], d.id) for d in self.documents for name in d.groups)


@dataclass(frozen=True)
class DemoUser:
    username: str
    groups: tuple[str, ...]


def citation_document(citation_id: str) -> str:
    """Passage IDs look like D-001-P1, so the document is everything before the last -P."""
    return citation_id.rsplit("-P", 1)[0]


def load_seed(seed_dir: Path) -> Seed:
    raw: dict[str, Any] = json.loads((seed_dir / "graph.json").read_text())
    passage_doc = {p["id"]: p["doc"] for p in raw["passages"]}
    return Seed(
        groups=tuple(Group(**g) for g in raw["groups"]),
        documents=tuple(Document(**{**d, "groups": tuple(d["groups"])}) for d in raw["documents"]),
        passages=tuple(Passage(**{**p, "embedding": tuple(p["embedding"])}) for p in raw["passages"]),
        entities=tuple(Entity(**e) for e in raw["entities"]),
        communities=tuple(Community(**{**c, "members": tuple(c["members"])}) for c in raw["communities"]),
        facts=tuple(Fact(**f, doc=passage_doc[f["passage"]]) for f in raw["facts"]),
    )


def load_users(seed_dir: Path) -> tuple[DemoUser, ...]:
    raw: dict[str, Any] = json.loads((seed_dir / "users.json").read_text())
    return tuple(DemoUser(u["username"], tuple(u["groups"])) for u in raw["users"])
