"""Thin client around the Ollama HTTP API.

Kept dependency-free at import time — ``httpx`` is only imported when you
actually call ``generate``. Records ``{model, seed, temperature, prompt_hash}``
alongside each response so runs stay reproducible and auditable.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LLMTrace:
    model: str
    seed: int
    temperature: float
    prompt_hash: str
    response: str
    meta: dict[str, Any] = field(default_factory=dict)


class OllamaClient:
    def __init__(
        self,
        model: str = "qwen2.5-coder:7b",
        endpoint: str = "http://localhost:11434",
        seed: int = 42,
        temperature: float = 0.1,
    ) -> None:
        self.model = model
        self.endpoint = endpoint.rstrip("/")
        self.seed = seed
        self.temperature = temperature

    def generate(self, prompt: str, timeout: float = 60.0) -> LLMTrace:
        import httpx  # local import so the core package doesn't require it

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"seed": self.seed, "temperature": self.temperature},
        }
        resp = httpx.post(f"{self.endpoint}/api/generate", json=payload, timeout=timeout)
        resp.raise_for_status()
        body = resp.json()
        return LLMTrace(
            model=self.model,
            seed=self.seed,
            temperature=self.temperature,
            prompt_hash=hashlib.sha256(prompt.encode()).hexdigest(),
            response=body.get("response", ""),
            meta={k: v for k, v in body.items() if k != "response"},
        )

    @staticmethod
    def prompt_hash(prompt: str) -> str:
        return hashlib.sha256(prompt.encode()).hexdigest()

    @staticmethod
    def dump_trace(trace: LLMTrace) -> str:
        return json.dumps(
            {
                "model": trace.model,
                "seed": trace.seed,
                "temperature": trace.temperature,
                "prompt_hash": trace.prompt_hash,
                "response": trace.response,
            },
            ensure_ascii=False,
            indent=2,
        )
