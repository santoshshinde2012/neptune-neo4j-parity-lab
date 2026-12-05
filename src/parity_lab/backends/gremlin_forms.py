"""Gremlin forms of the questions. Only standard steps (no lambdas), so they also suit Neptune's Gremlin."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any

from gremlin_python.process.graph_traversal import __
from gremlin_python.process.traversal import Order, P, T, TextP

from parity_lab.model import Row

GremlinQuery = Callable[[Any, dict[str, Any]], list[Row]]


def _docs(p: dict[str, Any]) -> list[str]:
    return list(p["docs"])


def readable_documents(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.V()
        .has_label("Document")
        .has_id(P.within(_docs(p)))
        .as_("d")
        .out("HAS_PASSAGE")
        .has("page", 1)
        .as_("p")
        .select("d", "p")
        .by("title")
        .by(T.id)
        .to_list()
    )
    return [Row(r["d"], (r["p"],)) for r in rows]


def who_supplies(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.V()
        .has("Entity", "name", p["part"])
        .in_e("SUPPLIES")
        .has("doc", P.within(_docs(p)))
        .as_("f")
        .out_v()
        .as_("v")
        .select("v", "f")
        .by("name")
        .by("passage")
        .to_list()
    )
    return [Row(r["v"], (r["f"],)) for r in rows]


def parts_from_vendor(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.V()
        .has("Entity", "name", p["vendor"])
        .out_e("SUPPLIES")
        .has("doc", P.within(_docs(p)))
        .as_("f")
        .in_v()
        .as_("part")
        .select("part", "f")
        .by("name")
        .by("passage")
        .to_list()
    )
    return [Row(r["part"], (r["f"],)) for r in rows]


def vendor_risk(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.V()
        .has("Entity", "name", p["vendor"])
        .out_e("RATED")
        .has("doc", P.within(_docs(p)))
        .as_("r")
        .in_v()
        .as_("level")
        .select("level", "r")
        .by("name")
        .by("passage")
        .to_list()
    )
    return [Row(r["level"], (r["r"],)) for r in rows]


def high_risk_parts(g: Any, p: dict[str, Any]) -> list[Row]:
    docs = _docs(p)
    rows = (
        g.V()
        .has("Entity", "name", p["product"])
        .out_e("CONTAINS")
        .has("doc", P.within(docs))
        .as_("c")
        .in_v()
        .as_("part")
        .in_e("SUPPLIES")
        .has("doc", P.within(docs))
        .as_("s")
        .out_v()
        .out_e("RATED")
        .has("doc", P.within(docs))
        .as_("r")
        .in_v()
        .has("name", "High")
        .select("part", "c", "s", "r")
        .by("name")
        .by("passage")
        .by("passage")
        .by("passage")
        .to_list()
    )
    return [Row(r["part"], (r["c"], r["s"], r["r"])) for r in rows]


def _path_rows(paths: list[Any]) -> list[tuple[list[Any], list[Any]]]:
    out = []
    for path in paths:
        objects = list(path.objects)
        out.append((objects[0::2], objects[1::2]))
    return out


def neighborhood(g: Any, p: dict[str, Any]) -> list[Row]:
    paths = (
        g.V()
        .has("Entity", "name", p["entity"])
        .repeat(__.both_e().has("doc", P.within(_docs(p))).other_v().simple_path())
        .emit()
        .times(2)
        .has_label("Entity")
        .path()
        .by("name")
        .by("passage")
        .to_list()
    )
    rows = []
    for names, cites in _path_rows(paths):
        if names[-1] != names[0]:
            rows.append(Row(names[-1], tuple(cites)))
    return rows


def passages_per_document(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.V()
        .has_label("Document")
        .has_id(P.within(_docs(p)))
        .project("t", "c")
        .by("title")
        .by(__.out("HAS_PASSAGE").id_().fold())
        .to_list()
    )
    return [Row(f"{r['t']}: {len(r['c'])}", tuple(r["c"])) for r in rows]


def vendors_without_high_risk(g: Any, p: dict[str, Any]) -> list[Row]:
    docs = _docs(p)
    rows = (
        g.V()
        .has("Entity", "kind", "Vendor")
        .where(__.out_e("SUPPLIES").has("doc", P.within(docs)))
        .not_(__.out_e("RATED").has("doc", P.within(docs)).in_v().has("name", "High"))
        .project("v", "c")
        .by("name")
        .by(__.out_e("SUPPLIES").has("doc", P.within(docs)).values("passage").fold())
        .to_list()
    )
    return [Row(r["v"], tuple(r["c"])) for r in rows]


def parts_with_supplier(g: Any, p: dict[str, Any]) -> list[Row]:
    docs = _docs(p)
    rows = (
        g.V()
        .has("Entity", "kind", "Part")
        .where(__.in_e("SUPPLIES").has("doc", P.within(docs)))
        .project("n", "c")
        .by("name")
        .by(__.in_e("SUPPLIES").has("doc", P.within(docs)).values("passage").fold())
        .to_list()
    )
    return [Row(r["n"], tuple(r["c"])) for r in rows]


def supply_parties(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.E()
        .has_label("SUPPLIES")
        .has("doc", P.within(_docs(p)))
        .project("v", "p", "c")
        .by(__.out_v().values("name"))
        .by(__.in_v().values("name"))
        .by("passage")
        .to_list()
    )
    return [Row(r["v"], (r["c"],)) for r in rows] + [Row(r["p"], (r["c"],)) for r in rows]


def shortest_chain(g: Any, p: dict[str, Any]) -> list[Row]:
    paths = (
        g.V()
        .has("Entity", "name", p["source"])
        .repeat(__.both_e().has("doc", P.within(_docs(p))).other_v().simple_path())
        .until(__.has("name", p["target"]).or_().loops().is_(int(p["max_hops"])))
        .has("name", p["target"])
        .path()
        .by("name")
        .by("passage")
        .to_list()
    )
    found = _path_rows(paths)
    if not found:
        return []
    shortest = min(len(cites) for _, cites in found)
    return [Row(" > ".join(names), tuple(cites)) for names, cites in found if len(cites) == shortest]


def keyword_search(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.V()
        .has_label("Document")
        .has_id(P.within(_docs(p)))
        .as_("d")
        .out("HAS_PASSAGE")
        .has("text", TextP.containing(str(p["term"]).lower()))
        .as_("p")
        .select("d", "p")
        .by("title")
        .by(T.id)
        .to_list()
    )
    return [Row(r["d"], (r["p"],)) for r in rows]


def document_field(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.V()
        .has_label("Document")
        .has_id(P.within(_docs(p)))
        .project("t", "f", "id")
        .by("title")
        .by(str(p["field"]))
        .by(T.id)
        .to_list()
    )
    return [Row(f"{r['t']} / {r['f']}", (f"{r['id']}-P1",)) for r in rows]


def reviewed_since(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.V()
        .has_label("Document")
        .has_id(P.within(_docs(p)))
        .has("reviewed", P.gte(str(p["since"])))
        .project("t", "id")
        .by("title")
        .by(T.id)
        .to_list()
    )
    return [Row(r["t"], (f"{r['id']}-P1",)) for r in rows]


def latest_reviewed(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.V()
        .has_label("Document")
        .has_id(P.within(_docs(p)))
        .order()
        .by("reviewed", Order.desc)
        .limit(int(p["n"]))
        .project("t", "id")
        .by("title")
        .by(T.id)
        .to_list()
    )
    return [Row(r["t"], (f"{r['id']}-P1",)) for r in rows]


def community_peers(g: Any, p: dict[str, Any]) -> list[Row]:
    rows = (
        g.V()
        .has("Entity", "name", p["entity"])
        .as_("a")
        .out("IN_COMMUNITY")
        .in_("IN_COMMUNITY")
        .where(P.neq("a"))
        .as_("b")
        .in_("MENTIONS")
        .as_("p")
        .in_("HAS_PASSAGE")
        .has_id(P.within(_docs(p)))
        .select("b", "p")
        .by("name")
        .by(T.id)
        .to_list()
    )
    return [Row(r["b"], (r["p"],)) for r in rows]


def _pivot(g: Any, p: dict[str, Any], *, guarded: bool) -> list[Row]:
    """Keyword seed in readable passages, then one hop over facts. Unguarded only for the pivot probe (P01)."""
    hop = (
        g.V()
        .has_label("Document")
        .has_id(P.within(_docs(p)))
        .out("HAS_PASSAGE")
        .has("text", TextP.containing(str(p["term"]).lower()))
        .as_("s")
        .out("MENTIONS")
        .both_e()
    )
    hop = hop.has("doc", P.within(_docs(p))) if guarded else hop.has("doc")
    rows = (
        hop.as_("f")
        .select("s", "f")
        .by(T.id)
        .by(
            __.project("a", "t", "b", "c")
            .by(__.out_v().values("name"))
            .by(T.label)
            .by(__.in_v().values("name"))
            .by(__.values("passage"))
        )
        .to_list()
    )
    return [Row(f"{r['f']['a']} {r['f']['t']} {r['f']['b']}", (r["s"], r["f"]["c"])) for r in rows]


def retrieval_pivot(g: Any, p: dict[str, Any]) -> list[Row]:
    return _pivot(g, p, guarded=True)


def naive_pivot(g: Any, p: dict[str, Any]) -> list[Row]:
    return _pivot(g, p, guarded=False)


# Question ID to Gremlin form. Q13 (vector search) has none: Neptune Database has no vector index.
GREMLIN_FORMS: Mapping[str, GremlinQuery] = MappingProxyType(
    {
        "Q01": readable_documents,
        "Q02": who_supplies,
        "Q03": parts_from_vendor,
        "Q04": vendor_risk,
        "Q05": high_risk_parts,
        "Q06": neighborhood,
        "Q07": passages_per_document,
        "Q08": vendors_without_high_risk,
        "Q09": parts_with_supplier,
        "Q10": supply_parties,
        "Q11": shortest_chain,
        "Q12": keyword_search,
        "Q14": document_field,
        "Q15": reviewed_since,
        "Q16": latest_reviewed,
        "Q17": community_peers,
        "Q18": retrieval_pivot,
        # Not a product question: the unfiltered pivot probe used by `parity pivot` (see parity_lab.pivot).
        "P01": naive_pivot,
    }
)
