"""Shared plumbing for council agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class Verdict:
    agent: str
    severity: float  # 0..1
    summary: str
    evidence: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


class Agent(Protocol):
    """Minimal interface. Implementations may be rule-based or LLM-backed."""

    name: str

    def review(self, context: dict[str, Any]) -> Verdict: ...
