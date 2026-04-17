"""Runtime configuration.

All tunables live here so the rest of the pipeline can stay dependency-free.
Values can be overridden by a ``.risktool.yaml`` at the repo root.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class RiskWeights:
    """Coefficients for the composite risk score (0..1 range each)."""

    blast_radius: float = 0.35
    fan_out: float = 0.15
    defect_density: float = 0.30
    test_shield: float = 0.20  # subtracted: more tests → lower risk


@dataclass
class CouncilConfig:
    """Toggle individual perspective agents. Disabled by default for MVP."""

    enabled: bool = False
    dependency_analyst: bool = True
    contract_guardian: bool = True
    historian: bool = True
    test_auditor: bool = True
    security_sentinel: bool = False
    performance_observer: bool = False
    red_team: bool = False
    synthesizer: str = "rule"  # "rule" | "llm"


@dataclass
class LLMConfig:
    model: str = "qwen2.5-coder:7b"
    endpoint: str = "http://localhost:11434"
    max_nodes: int = 10  # only analyze top-N risky nodes
    temperature: float = 0.1
    seed: int = 42


@dataclass
class Config:
    languages: list[str] = field(default_factory=lambda: ["python"])
    history_window_days: int = 365
    propagation: str = "bfs"  # "bfs" | "pagerank"
    max_depth: int = 4
    top_n: int = 10
    weights: RiskWeights = field(default_factory=RiskWeights)
    council: CouncilConfig = field(default_factory=CouncilConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)

    @classmethod
    def load(cls, repo_root: Path) -> Config:
        path = repo_root / ".risktool.yaml"
        if not path.exists():
            return cls()
        data: dict[str, Any] = yaml.safe_load(path.read_text()) or {}
        return _merge(cls(), data)


def _merge(cfg: Config, data: dict[str, Any]) -> Config:
    for key, value in data.items():
        if not hasattr(cfg, key):
            continue
        current = getattr(cfg, key)
        if isinstance(value, dict) and hasattr(current, "__dataclass_fields__"):
            for sub_key, sub_val in value.items():
                if hasattr(current, sub_key):
                    setattr(current, sub_key, sub_val)
        else:
            setattr(cfg, key, value)
    return cfg
