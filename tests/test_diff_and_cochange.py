"""Tests for DiffParser and CoChangeExtractor against an in-memory git repo."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from risktool.diff.parser import DiffParser
from risktool.graph.cochange import CoChangeExtractor


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def tmp_repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@e.st")
    _git(tmp_path, "config", "user.name", "tester")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    return tmp_path


def _commit(repo: Path, message: str, files: dict[str, str]) -> None:
    for rel, body in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


def test_diff_parser_picks_up_modified_methods(tmp_repo: Path) -> None:
    _commit(
        tmp_repo,
        "init",
        {
            "pkg/__init__.py": "",
            "pkg/mod.py": "def alpha():\n    return 1\n\ndef beta():\n    return 2\n",
        },
    )
    _commit(
        tmp_repo,
        "tweak alpha",
        {"pkg/mod.py": "def alpha():\n    return 11\n\ndef beta():\n    return 2\n"},
    )

    changed = DiffParser(tmp_repo, "HEAD~1", "HEAD").changed_symbols()
    names = [c.name for c in changed]
    assert "alpha" in names
    for c in changed:
        assert c.file.endswith("pkg/mod.py")
        assert c.start_line > 0


def test_cochange_emits_symmetric_edges(tmp_repo: Path) -> None:
    _commit(
        tmp_repo,
        "init a+b",
        {"a.py": "A=1\n", "b.py": "B=1\n"},
    )
    _commit(
        tmp_repo,
        "change a+b together #1",
        {"a.py": "A=2\n", "b.py": "B=2\n"},
    )
    _commit(
        tmp_repo,
        "change a+b together #2",
        {"a.py": "A=3\n", "b.py": "B=3\n"},
    )

    edges = list(CoChangeExtractor(tmp_repo, window_days=3650).iter_edges())
    pairs = {(u, v) for u, v, _ in edges}
    assert ("file:a.py", "file:b.py") in pairs
    assert ("file:b.py", "file:a.py") in pairs
    for _, _, attrs in edges:
        assert attrs["layer"] == "cochange"
        assert attrs["weight"] >= 2.0
