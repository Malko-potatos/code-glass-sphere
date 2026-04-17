"""Layered graph orchestrator.

Combines independent graph layers (call graph, co-change, later: data-flow)
into a single ``networkx.MultiDiGraph`` keyed by canonical symbol IDs. Each
edge carries a ``layer`` attribute and optional weight.
"""

from __future__ import annotations

from dataclasses import dataclass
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
            nodes_by_file.setdefault(attrs["file"], []).append(node_id)
        for caller, callee, attrs in call_extractor.iter_edges():
            graph.add_edge(caller, callee, layer="call", **attrs)

        cochange = CoChangeExtractor(self.repo_path, self.cfg.history_window_days)
        for a, b, attrs in cochange.iter_edges():
            if a in graph and b in graph:
                graph.add_edge(a, b, layer="cochange", **attrs)

        return LayeredGraph(graph=graph, nodes_by_file=nodes_by_file)
