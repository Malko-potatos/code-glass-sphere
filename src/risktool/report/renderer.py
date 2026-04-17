"""Render scored nodes + council verdicts for humans and machines."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from risktool.analysis.risk_scorer import ScoredNode
from risktool.council.synthesizer import CouncilReport


def render_terminal(
    scored: list[ScoredNode],
    council: CouncilReport | None,
    *,
    top_n: int = 10,
    console: Console | None = None,
) -> None:
    console = console or Console()

    table = Table(title=f"Top {top_n} risky symbols", show_lines=False)
    table.add_column("#", justify="right", style="dim")
    table.add_column("symbol")
    table.add_column("score", justify="right")
    table.add_column("blast", justify="right")
    table.add_column("fan-out", justify="right")
    table.add_column("defects", justify="right")
    table.add_column("tests", justify="right")

    for idx, node in enumerate(scored[:top_n], start=1):
        c = node.components
        table.add_row(
            str(idx),
            node.node_id,
            f"{node.score:.3f}",
            f"{c['blast_radius']:.2f}",
            f"{c['fan_out']:.2f}",
            f"{c['defect_density']:.2f}",
            f"{c['test_shield']:.2f}",
        )
    console.print(table)

    if council is not None and council.verdicts:
        console.print(Panel(council.narrative, title="Council", border_style="yellow"))


def render_json(
    scored: list[ScoredNode],
    council: CouncilReport | None,
    *,
    meta: dict[str, Any] | None = None,
) -> str:
    payload = {
        "meta": meta or {},
        "scored": [asdict(s) for s in scored],
        "council": None
        if council is None
        else {
            "overall_severity": council.overall_severity,
            "disagreement": council.disagreement,
            "verdicts": [asdict(v) for v in council.verdicts],
            "narrative": council.narrative,
        },
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
