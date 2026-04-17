"""Tests for the call-graph-based test_shield component."""

from __future__ import annotations

from pathlib import Path

from risktool.analysis.test_shield import compute_shield
from risktool.config import Config
from risktool.graph.builder import GraphBuilder


def _write(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)


def _build(repo: Path) -> tuple:
    layered = GraphBuilder(repo, Config()).build()
    shield = compute_shield(layered, max_depth=4, saturation=2)
    return layered, shield


def test_covered_symbol_gets_shield_uncovered_does_not(tmp_path: Path) -> None:
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(
        tmp_path / "pkg" / "lib.py",
        "def covered():\n    return 1\n\ndef untouched():\n    return 2\n",
    )
    _write(
        tmp_path / "tests" / "test_lib.py",
        "from pkg.lib import covered\n\ndef test_covered():\n    assert covered() == 1\n",
    )

    _, shield = _build(tmp_path)

    assert shield["pkg.lib.covered"] > 0.0
    assert shield["pkg.lib.untouched"] == 0.0
    # the test function itself is treated as fully shielded
    assert shield["tests.test_lib.test_covered"] == 1.0


def test_shield_saturates_with_multiple_tests(tmp_path: Path) -> None:
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "lib.py", "def target():\n    return 1\n")
    for i in range(3):
        _write(
            tmp_path / "tests" / f"test_{i}.py",
            f"from pkg.lib import target\n\ndef test_{i}():\n    assert target() == 1\n",
        )

    _, shield = _build(tmp_path)
    # saturation=2 → ≥2 reaching tests yields the ceiling
    assert shield["pkg.lib.target"] == 1.0


def test_file_shield_averages_member_shields(tmp_path: Path) -> None:
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(
        tmp_path / "pkg" / "mixed.py",
        "def covered():\n    return 1\n\ndef lonely():\n    return 2\n",
    )
    _write(
        tmp_path / "tests" / "test_mixed.py",
        "from pkg.mixed import covered\n\ndef test_covered():\n    assert covered() == 1\n",
    )

    _, shield = _build(tmp_path)
    file_shield = shield["file:pkg/mixed.py"]
    # one of two members is covered → file shield should be between 0 and 1
    assert 0.0 < file_shield < 1.0
