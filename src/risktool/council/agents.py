"""Stub implementations of the six specialist agents plus the red-team.

Each agent consumes a narrow sub-context so even a 7B local model stays
within its attention budget. The rule-based defaults below let the council
run without any LLM — the LLM backend is wired in by swapping ``review``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from risktool.council.base import Verdict


@dataclass
class DependencyAnalyst:
    """Looks at blast radius and fan-out on the call graph."""

    name: str = "dependency_analyst"

    def review(self, context: dict[str, Any]) -> Verdict:
        reached = len(context.get("blast", {}).get("reached", []))
        severity = min(1.0, reached / 50.0)
        return Verdict(
            agent=self.name,
            severity=severity,
            summary=f"{reached} symbols reachable from the change set.",
        )


@dataclass
class ContractGuardian:
    """Flags public-API / signature breakage."""

    name: str = "contract_guardian"

    def review(self, context: dict[str, Any]) -> Verdict:
        # TODO: diff signatures of changed public symbols.
        return Verdict(agent=self.name, severity=0.0, summary="contract check pending")


@dataclass
class Historian:
    """Reasons over git history — defect density, churn, ownership."""

    name: str = "historian"

    def review(self, context: dict[str, Any]) -> Verdict:
        # TODO: pull PyDriller metrics for the touched files.
        return Verdict(agent=self.name, severity=0.0, summary="history check pending")


@dataclass
class TestAuditor:
    """Measures whether the changed code is covered by tests."""

    name: str = "test_auditor"

    def review(self, context: dict[str, Any]) -> Verdict:
        # TODO: map changed symbols to test files via import graph + coverage.
        return Verdict(agent=self.name, severity=0.0, summary="test coverage check pending")


@dataclass
class SecuritySentinel:
    """Looks for injection sinks, auth bypass patterns, secret handling."""

    name: str = "security_sentinel"

    def review(self, context: dict[str, Any]) -> Verdict:
        return Verdict(agent=self.name, severity=0.0, summary="security check pending")


@dataclass
class PerformanceObserver:
    """Estimates perf impact (hot paths, loops, N+1s)."""

    name: str = "performance_observer"

    def review(self, context: dict[str, Any]) -> Verdict:
        return Verdict(agent=self.name, severity=0.0, summary="perf check pending")


@dataclass
class RedTeam:
    """Confirmation-bias breaker: argues the *opposite* of the majority."""

    name: str = "red_team"

    def review(self, context: dict[str, Any]) -> Verdict:
        return Verdict(agent=self.name, severity=0.0, summary="red-team argument pending")
