"""Git co-change graph extraction via PyDriller.

Two files that get touched in the same commit often belong to the same
concept. We aggregate commits over a sliding window and emit weighted edges
between file-level nodes. A later pass projects these down to symbol nodes
when possible.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any


class CoChangeExtractor:
    def __init__(self, repo_path: Path, window_days: int) -> None:
        self.repo_path = repo_path
        self.window_days = window_days

    def iter_edges(self) -> Iterator[tuple[str, str, dict[str, Any]]]:
        """Yield ``(node_a, node_b, {"weight": n_cochanges})``.

        TODO: use ``pydriller.Repository(path, since=<now - window>)``,
        count per-pair co-changes, optionally dampen by commit size, and
        filter out rename-only / merge commits.
        """
        return iter(())
