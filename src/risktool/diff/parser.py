"""Extract changed symbols from a git diff range using PyDriller.

PyDriller's ``from_commit`` / ``to_commit`` filter has a known edge case in
small or non-linear histories where both endpoints get filtered out. We side-
step it by resolving ``base..head`` ourselves via ``git rev-list`` and passing
the explicit commit list to PyDriller.

``ModifiedFile.changed_methods`` (Lizard-backed) returns bare method names
without class context, so we keep the raw name plus line span here and let
:mod:`risktool.pipeline` resolve to call-graph qualnames.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from pydriller import Repository


@dataclass(frozen=True)
class ChangedSymbol:
    file: str              # repo-relative path
    name: str              # bare function / method name from PyDriller
    start_line: int
    end_line: int
    change_kind: str       # "added" | "modified" | "deleted"


class DiffParser:
    def __init__(self, repo_path: Path, base: str, head: str) -> None:
        self.repo_path = Path(repo_path).resolve()
        self.base = base
        self.head = head

    def changed_symbols(self) -> list[ChangedSymbol]:
        commit_hashes = _commit_range(self.repo_path, self.base, self.head)
        if not commit_hashes:
            return []
        repo = Repository(str(self.repo_path), only_commits=commit_hashes)
        results: list[ChangedSymbol] = []
        seen: set[tuple[str, str, int]] = set()
        for commit in repo.traverse_commits():
            if commit.merge:
                continue
            for mod in commit.modified_files:
                rel = mod.new_path or mod.old_path
                if not rel or not rel.endswith(".py"):
                    continue
                kind = _change_kind(mod.change_type.name if mod.change_type else "MODIFY")
                for method in mod.changed_methods or []:
                    start = int(getattr(method, "start_line", 0) or 0)
                    end = int(getattr(method, "end_line", 0) or 0)
                    name = (method.name or "").split("::")[-1].strip()
                    if not name:
                        continue
                    key = (rel, name, start)
                    if key in seen:
                        continue
                    seen.add(key)
                    results.append(
                        ChangedSymbol(
                            file=rel,
                            name=name,
                            start_line=start,
                            end_line=end,
                            change_kind=kind,
                        )
                    )
        return results


def _commit_range(repo: Path, base: str, head: str) -> list[str]:
    """Return the list of commit hashes in ``base..head`` (head-first)."""
    try:
        out = subprocess.check_output(
            ["git", "rev-list", f"{base}..{head}"],
            cwd=str(repo),
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []
    return [h.strip() for h in out.splitlines() if h.strip()]


def _change_kind(raw: str) -> str:
    mapping = {"ADD": "added", "MODIFY": "modified", "DELETE": "deleted", "RENAME": "modified"}
    return mapping.get(raw, "modified")
