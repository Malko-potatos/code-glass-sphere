"""Layered graph orchestrator.

Combines independent graph layers (call graph, co-change, later: data-flow)
into a single ``networkx.MultiDiGraph`` keyed by canonical symbol / file IDs.
Each edge carries a ``layer`` attribute and optional weight; extractors are
responsible for setting it so the builder stays layer-agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import networkx as nx

from risktool.config import Config
from risktool.graph.call_graph import CallGraphExtractor
from risktool.graph.cochange import CoChangeExtractor


@dataclass
class LayeredGraph:
    """A multi-layer graph plus a lookup for node metadata."""

    graph: nx.MultiDiGraph
    nodes_by_file: dict[str, list[str]]
    stats: dict[str, int] = field(default_factory=dict)

    def layer_subgraph(self, layer: str) -> nx.DiGraph:
        """Project the multi-graph down to a single layer as a DiGraph."""
        out = nx.DiGraph()
        out.add_nodes_from(self.graph.nodes(data=True))
        for u, v, data in self.graph.edges(data=True):
            if data.get("layer") == layer:
                out.add_edge(u, v, **data)
        return out


class GraphBuilder:
    def __init__(self, repo_path: Path, cfg: Config) -> None:
        self.repo_path = repo_path
        self.cfg = cfg

    def build(self) -> LayeredGraph:
        graph: nx.MultiDiGraph = nx.MultiDiGraph()
        nodes_by_file: dict[str, list[str]] = {}

        call_extractor = CallGraphExtractor(self.repo_path, self.cfg.languages)
        for node_id, attrs in call_extractor.iter_nodes():
            graph.add_node(node_id, **attrs)
            file_rel = attrs.get("file")
            if file_rel and attrs.get("kind") != "file":
                nodes_by_file.setdefault(file_rel, []).append(node_id)
        for src, dst, attrs in call_extractor.iter_edges():
            graph.add_edge(src, dst, **attrs)

        cochange = CoChangeExtractor(self.repo_path, self.cfg.history_window_days)
        for a, b, attrs in cochange.iter_edges():
            # file-level nodes are added by the call extractor under `file:<rel>`.
            # skip pairs where neither side is known to the call graph.
            if a in graph and b in graph:
                graph.add_edge(a, b, **attrs)

        stats = {
            "symbols": sum(
                1 for _, d in graph.nodes(data=True) if d.get("kind") in {"function", "method"}
            ),
            "files": sum(1 for _, d in graph.nodes(data=True) if d.get("kind") == "file"),
            "call_edges": sum(1 for _, _, d in graph.edges(data=True) if d.get("layer") == "call"),
            "cochange_edges": sum(
                1 for _, _, d in graph.edges(data=True) if d.get("layer") == "cochange"
            ),
            "unresolved_calls": call_extractor.unresolved_calls,
        }
        return LayeredGraph(graph=graph, nodes_by_file=nodes_by_file, stats=stats)
