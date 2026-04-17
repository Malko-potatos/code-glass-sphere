"""End-to-end orchestration: diff → graph → blast → score → council → report.

The pipeline is deliberately linear and side-effect free so it can also be
driven from tests or a future library API. Any stub that still raises
``NotImplementedError`` is caught at the CLI layer and surfaced as a warning
so users get a usable skeleton today.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from risktool.analysis.blast_radius import BlastRadius, BlastResult
from risktool.analysis.risk_scorer import RiskScorer, ScoredNode
from risktool.config import Config
from risktool.council.agents import (
    ContractGuardian,
    DependencyAnalyst,
    Historian,
    PerformanceObserver,
    RedTeam,
    SecuritySentinel,
    TestAuditor,
)
from risktool.council.base import Agent, Verdict
from risktool.council.synthesizer import CouncilReport, Synthesizer
from risktool.diff.parser import ChangedSymbol, DiffParser
from risktool.graph.builder import GraphBuilder, LayeredGraph


@dataclass
class AnalysisResult:
    changed: list[ChangedSymbol]
    graph: LayeredGraph
    blast: BlastResult
    scored: list[ScoredNode]
    council: CouncilReport | None
    warnings: list[str]


def run(repo_path: Path, base: str, head: str, cfg: Config) -> AnalysisResult:
    warnings: list[str] = []

    try:
        changed = DiffParser(repo_path, base, head).changed_symbols()
    except NotImplementedError as err:
        warnings.append(f"diff parser not wired yet: {err}")
        changed = []

    layered = GraphBuilder(repo_path, cfg).build()
    if layered.graph.number_of_nodes() == 0:
        warnings.append("graph is empty — call-graph / co-change extractors are stubs")

    seed_ids = [c.qualname for c in changed]
    blast = BlastRadius(layered, strategy=cfg.propagation, max_depth=cfg.max_depth).compute(seed_ids)
    scored = RiskScorer(layered, cfg.weights).score(blast)

    council = _run_council(cfg, blast, scored) if cfg.council.enabled else None

    return AnalysisResult(
        changed=changed,
        graph=layered,
        blast=blast,
        scored=scored,
        council=council,
        warnings=warnings,
    )


def _run_council(cfg: Config, blast: BlastResult, scored: list[ScoredNode]) -> CouncilReport:
    registry: list[tuple[str, Agent]] = [
        ("dependency_analyst", DependencyAnalyst()),
        ("contract_guardian", ContractGuardian()),
        ("historian", Historian()),
        ("test_auditor", TestAuditor()),
        ("security_sentinel", SecuritySentinel()),
        ("performance_observer", PerformanceObserver()),
        ("red_team", RedTeam()),
    ]
    ctx = {
        "blast": {"seeds": blast.seeds, "reached": list(blast.reached)},
        "scored_top": [s.node_id for s in scored[: cfg.top_n]],
    }
    verdicts: list[Verdict] = []
    for key, agent in registry:
        if not getattr(cfg.council, key, False):
            continue
        verdicts.append(agent.review(ctx))
    return Synthesizer(mode=cfg.council.synthesizer).synthesize(verdicts)
