"""Test coverage shield via call-graph reachability.

A symbol is "shielded" when tests can reach it. We don't run the test
suite — that would require executing arbitrary project code. Instead we
traverse the call layer forward from each detected test function and count
how many distinct tests reach each source symbol within ``max_depth`` hops.

The score is normalized so ``test_shield`` slots cleanly into the composite
risk equation (higher shield → lower risk).

Detection heuristics (pytest-shaped, kept intentionally simple):

* a node is a *test file* if its path contains a ``tests`` segment or its
  basename matches ``test_*.py`` / ``*_test.py``
* a node is a *test function* if it lives in a test file **and** its
  basename starts with ``test_`` (or is a method of a ``Test*`` class)
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from pathlib import PurePosixPath

import networkx as nx

from risktool.graph.builder import LayeredGraph

_TEST_FILE_RE = re.compile(r"(^|/)(test_[^/]+\.py|[^/]+_test\.py)$")


def compute_shield(
    layered: LayeredGraph,
    *,
    max_depth: int = 4,
    saturation: int = 3,
) -> dict[str, float]:
    """Return ``{node_id: test_shield}`` in [0, 1].

    ``saturation`` caps the score: a symbol reached by ≥ ``saturation`` tests
    scores 1.0, fewer linearly below. Files aggregate from their symbols.
    """
    graph = layered.graph
    call_layer = _call_only_view(graph)

    tests = list(_iter_test_functions(layered))
    reached_by: dict[str, set[str]] = defaultdict(set)

    for test in tests:
        visited = nx.single_source_shortest_path_length(call_layer, test, cutoff=max_depth)
        for node in visited:
            if node == test:
                continue
            reached_by[node].add(test)

    shield: dict[str, float] = {}
    for node, attrs in graph.nodes(data=True):
        kind = attrs.get("kind")
        if kind in {"function", "method"}:
            if _is_test_function(node, attrs, layered):
                shield[node] = 1.0
                continue
            n = len(reached_by.get(node, ()))
            shield[node] = min(1.0, n / saturation) if n else 0.0
        elif kind == "file":
            shield[node] = _file_shield(node, attrs, layered, shield_lookup=reached_by, saturation=saturation)

    return shield


# --------------------------------------------------------------------- helpers


def _call_only_view(graph: nx.MultiDiGraph) -> nx.DiGraph:
    """Return a simple DiGraph holding only ``call`` edges."""
    view: nx.DiGraph = nx.DiGraph()
    view.add_nodes_from(graph.nodes())
    for u, v, data in graph.edges(data=True):
        if data.get("layer") == "call":
            view.add_edge(u, v)
    return view


def _iter_test_functions(layered: LayeredGraph) -> Iterable[str]:
    for node, attrs in layered.graph.nodes(data=True):
        if attrs.get("kind") not in {"function", "method"}:
            continue
        if _is_test_function(node, attrs, layered):
            yield node


def _is_test_function(node: str, attrs: dict, layered: LayeredGraph) -> bool:
    file = attrs.get("file") or ""
    if not _is_test_file(file):
        return False
    basename = node.rsplit(".", 1)[-1]
    if basename.startswith("test_"):
        return True
    # Methods on a Test* class
    parts = node.split(".")
    for part in parts[:-1]:
        if part.startswith("Test") and len(part) > 4 and part[4].isupper():
            return True
    return False


def _is_test_file(rel_path: str) -> bool:
    if not rel_path:
        return False
    p = PurePosixPath(rel_path)
    if "tests" in p.parts or "test" in p.parts:
        return True
    return bool(_TEST_FILE_RE.search(rel_path))


def _file_shield(
    file_node: str,
    attrs: dict,
    layered: LayeredGraph,
    *,
    shield_lookup: dict[str, set[str]],
    saturation: int,
) -> float:
    rel = attrs.get("file")
    if not rel:
        return 0.0
    if _is_test_file(rel):
        return 1.0
    members = layered.nodes_by_file.get(rel, [])
    if not members:
        return 0.0
    # average of member symbol shields (0 when no tests reach a member)
    total = 0.0
    count = 0
    for m in members:
        m_attrs = layered.graph.nodes[m]
        if m_attrs.get("kind") not in {"function", "method"}:
            continue
        n = len(shield_lookup.get(m, ()))
        total += min(1.0, n / saturation) if n else 0.0
        count += 1
    return total / count if count else 0.0
