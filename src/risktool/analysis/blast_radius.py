"""Impact propagation on the layered graph.

Two strategies are supported:

* ``bfs`` — plain reverse-BFS capped at ``max_depth``. Fast, deterministic,
  easy to audit.
* ``pagerank`` — personalized PageRank seeded on the changed nodes. Produces
  a continuous influence score; useful when the graph is dense.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import networkx as nx

from risktool.graph.builder import LayeredGraph

Strategy = Literal["bfs", "pagerank"]


@dataclass
class BlastResult:
    """Per-node influence score relative to the seed set (0..1)."""

    seeds: list[str]
    scores: dict[str, float] = field(default_factory=dict)
    reached: set[str] = field(default_factory=set)

    def top(self, n: int) -> list[tuple[str, float]]:
        return sorted(self.scores.items(), key=lambda kv: kv[1], reverse=True)[:n]


class BlastRadius:
    def __init__(self, layered: LayeredGraph, strategy: Strategy = "bfs", max_depth: int = 4) -> None:
        self.layered = layered
        self.strategy = strategy
        self.max_depth = max_depth

    def compute(self, seeds: list[str]) -> BlastResult:
        present = [s for s in seeds if s in self.layered.graph]
        if not present:
            return BlastResult(seeds=seeds)
        if self.strategy == "pagerank":
            return self._pagerank(present)
        return self._bfs(present)

    def _bfs(self, seeds: list[str]) -> BlastResult:
        reversed_graph: nx.DiGraph = self.layered.graph.reverse(copy=False)
        scores: dict[str, float] = {}
        reached: set[str] = set()
        for seed in seeds:
            for node, depth in nx.single_source_shortest_path_length(
                reversed_graph, seed, cutoff=self.max_depth
            ).items():
                reached.add(node)
                influence = 1.0 / (1 + depth)
                scores[node] = max(scores.get(node, 0.0), influence)
        return BlastResult(seeds=seeds, scores=scores, reached=reached)

    def _pagerank(self, seeds: list[str]) -> BlastResult:
        personalization = {n: 0.0 for n in self.layered.graph.nodes}
        for s in seeds:
            personalization[s] = 1.0 / len(seeds)
        pr = nx.pagerank(
            self.layered.graph.reverse(copy=False),
            alpha=0.85,
            personalization=personalization,
        )
        return BlastResult(seeds=seeds, scores=dict(pr), reached=set(pr))
