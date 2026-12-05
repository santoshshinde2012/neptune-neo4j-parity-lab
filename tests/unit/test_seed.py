from __future__ import annotations

import json

from parity_lab.model import Seed, citation_document, load_users
from tests.conftest import ROOT, SEED_DIR


def test_ids_are_unique_strings(seed: Seed) -> None:
    ids = [x.id for coll in (seed.groups, seed.documents, seed.passages, seed.entities, seed.communities) for x in coll]
    assert len(ids) == len(set(ids))
    assert all(isinstance(i, str) and i for i in ids)


def test_references_resolve(seed: Seed) -> None:
    docs = {d.id for d in seed.documents}
    passages = {p.id: p for p in seed.passages}
    entities = {e.id for e in seed.entities}
    groups = {g.name for g in seed.groups}
    for d in seed.documents:
        assert set(d.groups) <= groups
        assert f"{d.id}-P1" in passages, "every document needs a page 1 passage"
    for p in seed.passages:
        assert p.doc in docs
        assert citation_document(p.id) == p.doc
        assert len(p.embedding) == 4
    for f in seed.facts:
        assert {f.source, f.target} <= entities
        assert f.doc == passages[f.passage].doc
    for c in seed.communities:
        assert set(c.members) <= entities


def test_mentions_and_reads(seed: Seed) -> None:
    assert ("D-001-P1", "E-orion") in seed.mentions()
    assert ("G-legal", "D-006") in seed.group_reads()
    assert ("G-procurement", "D-006") not in seed.group_reads()


def test_users_match_keycloak_realm() -> None:
    realm = json.loads((ROOT / "deploy" / "keycloak" / "parity-realm.json").read_text())
    from_realm = {u["username"]: sorted(g.strip("/") for g in u["groups"]) for u in realm["users"]}
    from_seed = {u.username: sorted(u.groups) for u in load_users(SEED_DIR)}
    assert from_realm == from_seed


def test_realm_has_no_literal_passwords() -> None:
    realm = json.loads((ROOT / "deploy" / "keycloak" / "parity-realm.json").read_text())
    values = {c["value"] for u in realm["users"] for c in u["credentials"]}
    assert values == {"${PARITY_DEMO_PASSWORD}"}
