"""End-to-end orchestration: diff → graph → blast → score → council → report.

The pipeline is deliberately linear and side-effect free so it can also be
driven from tests or a future library API.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from risktool.analysis.blast_radius import BlastRadius, BlastResult
from risktool.analysis.risk_scorer import RiskScorer, ScoredNode
from risktool.analysis.test_shield import compute_shield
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
    except Exception as err:  # broad: PyDriller surfaces many git-level errors
        warnings.append(f"diff parser failed ({type(err).__name__}): {err}")
        changed = []

    layered = GraphBuilder(repo_path, cfg).build()
    if layered.graph.number_of_nodes() == 0:
        warnings.append("graph is empty — no Python files found under repo root")

    shield = compute_shield(layered, max_depth=cfg.max_depth)
    for node_id, value in shield.items():
        layered.graph.nodes[node_id]["test_shield"] = value

    seed_ids, unmatched = _resolve_seeds(changed, layered)
    if unmatched:
        warnings.append(
            f"{unmatched}/{len(changed)} changed symbols could not be mapped to "
            "call-graph nodes (seeded at file level instead)"
        )

    blast = BlastRadius(layered, strategy=cfg.propagation, max_depth=cfg.max_depth).compute(seed_ids)
    scored = RiskScorer(layered, cfg.weights).score(blast)

    council = (
        _run_council(cfg, blast, scored, seed_ids, layered) if cfg.council.enabled else None
    )

    return AnalysisResult(
        changed=changed,
        graph=layered,
        blast=blast,
        scored=scored,
        council=council,
        warnings=warnings,
    )


def _resolve_seeds(
    changed: list[ChangedSymbol], layered: LayeredGraph
) -> tuple[list[str], int]:
    """Map ``ChangedSymbol`` records to graph node IDs.

    Resolution precedence, per changed method:
      1. exact line-range overlap with a function/method node in the same file
      2. basename match within the same file (e.g. ``compute``)
      3. fall back to the file node

    The returned ``unmatched`` count is the number of symbols that could
    only be resolved at the file level — useful for a warning.
    """
    seeds: set[str] = set()
    unmatched = 0
    for c in changed:
        file_node = f"file:{c.file}"
        if file_node in layered.graph:
            seeds.add(file_node)

        candidates: list[str] = layered.nodes_by_file.get(c.file, [])
        matched: str | None = None
        for node in candidates:
            attrs = layered.graph.nodes[node]
            if attrs.get("kind") not in {"function", "method"}:
                continue
            ln = int(attrs.get("lineno") or 0)
            en = int(attrs.get("endlineno") or 0)
            if c.start_line and ln <= c.start_line <= en:
                matched = node
                break
        if matched is None:
            basename_hits = [
                n
                for n in candidates
                if layered.graph.nodes[n].get("kind") in {"function", "method"}
                and n.rsplit(".", 1)[-1] == c.name
            ]
            if len(basename_hits) == 1:
                matched = basename_hits[0]

        if matched is not None:
            seeds.add(matched)
        else:
            unmatched += 1
    return sorted(seeds), unmatched


def _run_council(
    cfg: Config,
    blast: BlastResult,
    scored: list[ScoredNode],
    seed_ids: list[str],
    layered: LayeredGraph,
) -> CouncilReport:
    registry: list[tuple[str, Agent]] = [
        ("dependency_analyst", DependencyAnalyst()),
        ("contract_guardian", ContractGuardian()),
        ("historian", Historian()),
        ("test_auditor", TestAuditor()),
        ("security_sentinel", SecuritySentinel()),
        ("performance_observer", PerformanceObserver()),
        ("red_team", RedTeam()),
    ]
    changed_shields = [
        float(layered.graph.nodes[s].get("test_shield", 0.0))
        for s in seed_ids
        if layered.graph.nodes[s].get("kind") in {"function", "method"}
    ]
    ctx = {
        "blast": {"seeds": blast.seeds, "reached": list(blast.reached)},
        "scored_top": [s.node_id for s in scored[: cfg.top_n]],
        "changed_shields": changed_shields,
    }
    verdicts: list[Verdict] = []
    for key, agent in registry:
        if not getattr(cfg.council, key, False):
            continue
        verdicts.append(agent.review(ctx))
    return Synthesizer(mode=cfg.council.synthesizer).synthesize(verdicts)
