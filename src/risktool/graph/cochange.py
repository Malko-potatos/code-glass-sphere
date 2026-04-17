"""Git co-change graph extraction via PyDriller.

Two files that get touched together in the same commit often belong to the
same concept. We aggregate commits over a sliding window and emit a
symmetric, weighted edge between every pair that co-changed at least twice.

Heuristics:

* merge commits are skipped (their diffs are noise)
* commits touching more than ``max_files`` files are skipped (renames, mass
  reformats, initial imports)
* node IDs match the call-graph's ``file:<relpath>`` scheme so the builder
  can connect the layers without further translation
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from pydriller import Repository


class CoChangeExtractor:
    def __init__(self, repo_path: Path, window_days: int, max_files: int = 25) -> None:
        self.repo_path = Path(repo_path).resolve()
        self.window_days = window_days
        self.max_files = max_files

    def iter_edges(self) -> Iterator[tuple[str, str, dict[str, Any]]]:
        since = datetime.now(tz=timezone.utc) - timedelta(days=self.window_days)
        pair_counts: Counter[tuple[str, str]] = Counter()
        try:
            commits = Repository(str(self.repo_path), since=since)
            for commit in commits.traverse_commits():
                if commit.merge:
                    continue
                files = [
                    (m.new_path or m.old_path)
                    for m in commit.modified_files
                    if (m.new_path or m.old_path)
                    and (m.new_path or m.old_path).endswith(".py")
                ]
                if not files or len(files) > self.max_files:
                    continue
                files = sorted(set(files))
                for i, a in enumerate(files):
                    for b in files[i + 1 :]:
                        pair_counts[(a, b)] += 1
        except Exception:
            # fresh repos, shallow clones, or detached states can trip PyDriller —
            # co-change simply isn't available in those cases.
            return

        for (a, b), n in pair_counts.items():
            if n < 2:
                continue
            node_a = f"file:{a}"
            node_b = f"file:{b}"
            attrs = {"layer": "cochange", "weight": float(n)}
            yield node_a, node_b, attrs
            yield node_b, node_a, dict(attrs)
