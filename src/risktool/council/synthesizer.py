"""Reconcile per-agent verdicts into one report.

Two modes:

* ``rule`` — weighted max of severities, disagreement = stdev of severities.
  Deterministic, audit-friendly.
* ``llm`` — hand the structured verdicts to a local model for narrative
  synthesis (still a strict JSON-in / JSON-out contract).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

from risktool.council.base import Verdict


@dataclass
class CouncilReport:
    overall_severity: float
    disagreement: float
    verdicts: list[Verdict]
    narrative: str


class Synthesizer:
    def __init__(self, mode: str = "rule") -> None:
        if mode not in {"rule", "llm"}:
            raise ValueError(f"unknown synthesizer mode: {mode}")
        self.mode = mode

    def synthesize(self, verdicts: list[Verdict]) -> CouncilReport:
        if not verdicts:
            return CouncilReport(0.0, 0.0, [], "no verdicts")
        severities = [v.severity for v in verdicts]
        overall = max(severities)
        disagreement = statistics.pstdev(severities) if len(severities) > 1 else 0.0
        narrative = self._rule_narrative(verdicts, overall, disagreement)
        return CouncilReport(overall, disagreement, verdicts, narrative)

    @staticmethod
    def _rule_narrative(verdicts: list[Verdict], overall: float, disagreement: float) -> str:
        lines = [f"Overall severity: {overall:.2f} (disagreement: {disagreement:.2f})"]
        for v in sorted(verdicts, key=lambda x: x.severity, reverse=True):
            lines.append(f"  - [{v.agent}] {v.severity:.2f} — {v.summary}")
        return "\n".join(lines)
