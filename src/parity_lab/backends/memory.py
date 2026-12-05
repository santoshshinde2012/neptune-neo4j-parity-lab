"""`memory`: a pure-Python reference backend over the seed. No Docker, no network.

It answers a subset of the questions (the simple, single-hop ones plus Q05 and Q18) and refuses the rest with
`QueryNotAvailable`, exactly as a partial engine should. It exists to run the backend contract tests offline and
to show that a new engine plugs in through the registry without edits to the core.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from parity_lab.backends.registry import BackendContext, BackendSpec
from parity_lab.model import Row, Seed, load_seed
from parity_lab.ports import QueryNotAvailable
from parity_lab.questions import Question

Form = Callable[[Seed, dict[str, Any]], list[Row]]


def _entity(seed: Seed, entity_id: str) -> str:
    return next(e.name for e in seed.entities if e.id == entity_id)


def _facts(seed: Seed, kind: str, docs: set[str]) -> list[tuple[str, str, str]]:
    """(source name, target name, passage) for facts of one type in readable documents."""
    return [
        (_entity(seed, f.source), _entity(seed, f.target), f.passage)
        for f in seed.facts
        if f.type == kind and f.doc in docs
    ]


def _q01(seed: Seed, p: dict[str, Any]) -> list[Row]:
    docs = set(p["docs"])
    return [Row(d.title, (f"{d.id}-P1",)) for d in seed.documents if d.id in docs]


def _q02(seed: Seed, p: dict[str, Any]) -> list[Row]:
    return [Row(v, (cite,)) for v, part, cite in _facts(seed, "SUPPLIES", set(p["docs"])) if part == p["part"]]


def _q03(seed: Seed, p: dict[str, Any]) -> list[Row]:
    return [Row(part, (cite,)) for v, part, cite in _facts(seed, "SUPPLIES", set(p["docs"])) if v == p["vendor"]]


def _q04(seed: Seed, p: dict[str, Any]) -> list[Row]:
    return [Row(level, (cite,)) for v, level, cite in _facts(seed, "RATED", set(p["docs"])) if v == p["vendor"]]


def _q05(seed: Seed, p: dict[str, Any]) -> list[Row]:
    docs = set(p["docs"])
    rows = []
    for prod, part, c_cite in _facts(seed, "CONTAINS", docs):
        if prod != p["product"]:
            continue
        for vendor, supplied, s_cite in _facts(seed, "SUPPLIES", docs):
            if supplied != part:
                continue
            for rated, level, r_cite in _facts(seed, "RATED", docs):
                if rated == vendor and level == "High":
                    rows.append(Row(part, (c_cite, s_cite, r_cite)))
    return rows


def _q07(seed: Seed, p: dict[str, Any]) -> list[Row]:
    docs = set(p["docs"])
    rows = []
    for d in seed.documents:
        if d.id in docs:
            cites = tuple(x.id for x in seed.passages if x.doc == d.id)
            rows.append(Row(f"{d.title}: {len(cites)}", cites))
    return rows


def _pivot(seed: Seed, p: dict[str, Any], *, guarded: bool) -> list[Row]:
    docs = set(p["docs"])
    term = str(p["term"]).lower()
    rows = []
    for passage in seed.passages:
        if passage.doc not in docs or term not in passage.text.lower():
            continue
        entities = {e for pid, e in seed.mentions() if pid == passage.id}
        for f in seed.facts:
            if (f.source in entities or f.target in entities) and (f.doc in docs or not guarded):
                rows.append(
                    Row(f"{_entity(seed, f.source)} {f.type} {_entity(seed, f.target)}", (passage.id, f.passage))
                )
    return rows


def _q18(seed: Seed, p: dict[str, Any]) -> list[Row]:
    return _pivot(seed, p, guarded=True)


def _p01(seed: Seed, p: dict[str, Any]) -> list[Row]:
    return _pivot(seed, p, guarded=False)


FORMS: Mapping[str, Form] = {
    "Q01": _q01,
    "Q02": _q02,
    "Q03": _q03,
    "Q04": _q04,
    "Q05": _q05,
    "Q07": _q07,
    "Q18": _q18,
    "P01": _p01,
}


class MemoryAdapter:
    def __init__(self, seed: Seed | None = None, forms: Mapping[str, Form] = FORMS) -> None:
        self.name = "memory"
        self._seed = seed
        self._forms = forms

    def load(self, seed: Seed) -> None:
        self._seed = seed

    def _data(self) -> Seed:
        if self._seed is None:
            raise QueryNotAvailable("memory backend has no data; call load() first")
        return self._seed

    def readable_documents(self, groups: Sequence[str]) -> set[str]:
        if not groups:
            return set()
        wanted = set(groups)
        names = {g.id: g.name for g in self._data().groups}
        return {doc for group_id, doc in self._data().group_reads() if names[group_id] in wanted}

    def supports(self, question: Question) -> bool:
        return question.id in self._forms

    def run(self, question: Question, params: Mapping[str, Any]) -> list[Row]:
        form = self._forms.get(question.id)
        if form is None:
            raise QueryNotAvailable(f"{question.id} has no form for memory")
        return form(self._data(), dict(params))

    def server_version(self) -> str:
        return f"in-memory reference backend ({len(self._forms)} questions)"

    def close(self) -> None:
        pass


def _factory(ctx: BackendContext) -> MemoryAdapter:
    return MemoryAdapter(load_seed(ctx.settings.seed_dir))


SPEC = BackendSpec(
    name="memory",
    factory=_factory,
    description="Pure-Python reference backend over the seed; a subset of the questions, no Docker",
)
