"""Composite risk score per node.

    risk = w_br · blast_radius
         + w_fo · fan_out
         + w_dd · defect_density
         - w_ts · test_shield

Each component is normalized to [0, 1] across the affected set so the final
score stays comparable across PRs. ``test_shield`` reduces risk when the
changed code is covered by tests (still TODO — requires a coverage layer).
"""

from __future__ import annotations

from dataclasses import dataclass

import networkx as nx

from risktool.analysis.blast_radius import BlastResult
from risktool.config import RiskWeights
from risktool.graph.builder import LayeredGraph


@dataclass
class ScoredNode:
    node_id: str
    score: float
    components: dict[str, float]


class RiskScorer:
    def __init__(self, layered: LayeredGraph, weights: RiskWeights) -> None:
        self.layered = layered
        self.weights = weights

    def score(self, blast: BlastResult) -> list[ScoredNode]:
        if not blast.reached:
            return []
        graph = self.layered.graph
        fan_out = {n: graph.out_degree(n) for n in blast.reached}
        defect = {n: float(graph.nodes[n].get("defect_density", 0.0)) for n in blast.reached}
        tests = {n: float(graph.nodes[n].get("test_shield", 0.0)) for n in blast.reached}

        br_norm = _minmax(blast.scores)
        fo_norm = _minmax({n: float(v) for n, v in fan_out.items()})
        dd_norm = _minmax(defect)
        ts_norm = _minmax(tests)

        w = self.weights
        out: list[ScoredNode] = []
        for node in blast.reached:
            components = {
                "blast_radius": br_norm.get(node, 0.0),
                "fan_out": fo_norm.get(node, 0.0),
                "defect_density": dd_norm.get(node, 0.0),
                "test_shield": ts_norm.get(node, 0.0),
            }
            score = (
                w.blast_radius * components["blast_radius"]
                + w.fan_out * components["fan_out"]
                + w.defect_density * components["defect_density"]
                - w.test_shield * components["test_shield"]
            )
            out.append(ScoredNode(node_id=node, score=score, components=components))
        out.sort(key=lambda s: s.score, reverse=True)
        return out


def _minmax(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    lo, hi = min(values.values()), max(values.values())
    if hi - lo < 1e-9:
        return {k: 0.0 for k in values}
    return {k: (v - lo) / (hi - lo) for k, v in values.items()}


# Silence unused-import warning for nx: kept for future graph-centrality metrics.
_ = nx
