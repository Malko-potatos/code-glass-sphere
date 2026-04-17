"""tree-sitter backed call graph extraction.

Python-only in the MVP. Each function/method becomes a node whose ID is the
dotted qualified name ``<module>.<Class>.<func>``. Edges connect caller →
callee when a call expression's target can be resolved statically (best-effort
— aliases and dynamic dispatch stay unresolved and are logged).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any


class CallGraphExtractor:
    def __init__(self, repo_path: Path, languages: list[str]) -> None:
        self.repo_path = repo_path
        self.languages = languages

    def iter_nodes(self) -> Iterator[tuple[str, dict[str, Any]]]:
        """Yield ``(node_id, attrs)`` for every function/method in the repo.

        TODO: walk Python files with tree-sitter-python, capture
        ``function_definition`` and ``class_definition`` nodes, and produce
        attrs = {"file", "lineno", "endlineno", "qualname", "kind"}.
        """
        return iter(())

    def iter_edges(self) -> Iterator[tuple[str, str, dict[str, Any]]]:
        """Yield ``(caller, callee, attrs)`` for resolvable call edges.

        TODO: second pass — for each call site, resolve the callee by:
          1. local scope (same module)
          2. imported names (tracked via ``import_from_statement`` captures)
          3. class attribute access (heuristic)
        """
        return iter(())
