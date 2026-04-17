"""Smoke tests for the risk pipeline."""

from __future__ import annotations

import networkx as nx

from risktool.analysis.blast_radius import BlastRadius
from risktool.analysis.risk_scorer import RiskScorer
from risktool.config import Config, RiskWeights
from risktool.council.agents import DependencyAnalyst
from risktool.council.synthesizer import Synthesizer
from risktool.graph.builder import LayeredGraph


def _sample_graph() -> LayeredGraph:
    g: nx.MultiDiGraph = nx.MultiDiGraph()
    for name in ("a", "b", "c", "d"):
        g.add_node(name, file=f"{name}.py")
    # call edges: a → b → c, b → d
    g.add_edge("a", "b", layer="call")
    g.add_edge("b", "c", layer="call")
    g.add_edge("b", "d", layer="call")
    return LayeredGraph(graph=g, nodes_by_file={})


def test_bfs_blast_radius_covers_upstream_callers() -> None:
    layered = _sample_graph()
    result = BlastRadius(layered, strategy="bfs", max_depth=4).compute(["c"])
    # Reverse-BFS from c reaches b and a.
    assert "a" in result.reached
    assert "b" in result.reached
    assert result.scores["c"] >= result.scores["a"]


def test_risk_scorer_produces_sorted_output() -> None:
    layered = _sample_graph()
    blast = BlastRadius(layered).compute(["c"])
    scored = RiskScorer(layered, RiskWeights()).score(blast)
    assert scored, "expected non-empty scored list"
    severities = [s.score for s in scored]
    assert severities == sorted(severities, reverse=True)


def test_synthesizer_rule_mode_reports_disagreement() -> None:
    analyst = DependencyAnalyst()
    ctx = {"blast": {"reached": ["a", "b", "c"]}}
    report = Synthesizer(mode="rule").synthesize([analyst.review(ctx)])
    assert report.overall_severity >= 0.0
    assert "dependency_analyst" in report.narrative


def test_config_defaults_are_sensible() -> None:
    cfg = Config()
    assert 0.0 < cfg.weights.blast_radius <= 1.0
    assert cfg.propagation in {"bfs", "pagerank"}
    assert cfg.council.enabled is False
