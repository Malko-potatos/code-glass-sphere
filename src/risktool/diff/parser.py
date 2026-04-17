"""Extract changed symbols from a git diff range.

MVP strategy: use PyDriller to walk commits between ``base`` and ``head`` and
collect modified methods per file. A follow-up will resolve these to fully
qualified call-graph node IDs.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ChangedSymbol:
    file: str
    qualname: str  # e.g. ``pkg.module.Class.method``
    start_line: int
    end_line: int
    change_kind: str  # "added" | "modified" | "deleted"


class DiffParser:
    """Resolve the diff range ``base..head`` into a list of changed symbols."""

    def __init__(self, repo_path: Path, base: str, head: str) -> None:
        self.repo_path = repo_path
        self.base = base
        self.head = head

    def changed_symbols(self) -> list[ChangedSymbol]:
        """Return the list of symbols touched by the diff range.

        TODO: wire PyDriller's ``Repository(..., from_commit=base, to_commit=head)``
        and translate ``ModifiedFile.changed_methods`` into ``ChangedSymbol``.
        """
        raise NotImplementedError("DiffParser.changed_symbols: pending MVP impl")
