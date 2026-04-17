"""Tests for the tree-sitter call graph extractor."""

from __future__ import annotations

from pathlib import Path

from risktool.graph.call_graph import CallGraphExtractor


def _write(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)


def test_module_and_class_qualnames(tmp_path: Path) -> None:
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(
        tmp_path / "pkg" / "mod.py",
        """
def top_level():
    return 1


class Widget:
    def method(self):
        return top_level()

    def other(self):
        return self.method()
""",
    )
    ex = CallGraphExtractor(tmp_path, ["python"])
    nodes = dict(ex.iter_nodes())
    edges = list(ex.iter_edges())

    assert "pkg.mod.top_level" in nodes
    assert "pkg.mod.Widget.method" in nodes
    assert "pkg.mod.Widget.other" in nodes
    assert nodes["pkg.mod.Widget.method"]["kind"] == "method"
    assert nodes["pkg.mod.top_level"]["kind"] == "function"
    # containment both directions
    containment = {(u, v) for u, v, d in edges if d.get("layer") == "contains"}
    assert ("pkg.mod.top_level", "file:pkg/mod.py") in containment
    assert ("file:pkg/mod.py", "pkg.mod.top_level") in containment


def test_call_edge_resolves_across_imports(tmp_path: Path) -> None:
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "lib.py", "def helper():\n    return 1\n")
    _write(
        tmp_path / "pkg" / "app.py",
        "from pkg.lib import helper\n\ndef run():\n    return helper()\n",
    )
    ex = CallGraphExtractor(tmp_path, ["python"])
    list(ex.iter_nodes())
    edges = [(u, v) for u, v, d in ex.iter_edges() if d.get("layer") == "call"]
    assert ("pkg.app.run", "pkg.lib.helper") in edges


def test_unresolved_calls_are_counted_not_crashing(tmp_path: Path) -> None:
    _write(
        tmp_path / "solo.py",
        "def f():\n    unknown_external()\n    return 0\n",
    )
    ex = CallGraphExtractor(tmp_path, ["python"])
    list(ex.iter_nodes())
    list(ex.iter_edges())
    assert ex.unresolved_calls == 1
