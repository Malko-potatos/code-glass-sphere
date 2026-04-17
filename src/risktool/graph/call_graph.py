"""tree-sitter backed call graph extraction (Python MVP).

Emits four kinds of output:

* **symbol nodes** — one per function / method, keyed by dotted qualname.
* **file nodes** — one per parsed ``.py`` file, keyed by ``file:<relpath>``.
* **call edges** — ``caller → callee`` when the call site resolves.
* **containment edges** — bidirectional ``symbol ↔ file`` so the blast-radius
  walk can cross layers (a changed file lights up its symbols, a changed
  symbol lights up its file).

Resolution strategy for a call ``x()`` inside module ``M``:

1. if ``x`` is a tracked import alias for module ``M`` → use that qualname
2. else if ``M.x`` is a defined symbol → use it
3. else if exactly one symbol with basename ``x`` exists repo-wide → use it
4. otherwise drop (and count as unresolved)

For ``obj.method(...)`` we currently resolve by *attribute basename* only —
good enough for aggregate blast radius, imprecise for OO-heavy code.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tree_sitter import Language, Node, Parser

try:
    import tree_sitter_python as _ts_python
except ImportError as err:  # pragma: no cover - import-time guard
    raise RuntimeError(
        "tree-sitter-python is required. Install with `pip install tree-sitter-python`."
    ) from err

_PY_LANGUAGE = Language(_ts_python.language())


@dataclass
class _FileIndex:
    """Per-file parse output before cross-file resolution."""

    module: str
    path: Path
    functions: list[tuple[str, int, int, str]] = field(default_factory=list)
    #                   qualname, start, end, kind
    call_sites: list[tuple[str, str, bool]] = field(default_factory=list)
    #                    caller_qualname, callee_name, is_attribute
    imports: dict[str, str] = field(default_factory=dict)
    #                 local_name → target qualname


class CallGraphExtractor:
    def __init__(self, repo_path: Path, languages: list[str]) -> None:
        self.repo_path = repo_path.resolve()
        self.languages = languages
        self._parser = Parser(_PY_LANGUAGE)
        self._indexes: list[_FileIndex] | None = None
        self._defs: dict[str, dict[str, Any]] = {}
        self._by_basename: dict[str, list[str]] = defaultdict(list)
        self.unresolved_calls = 0

    # ------------------------------------------------------------------ API

    def iter_nodes(self) -> Iterator[tuple[str, dict[str, Any]]]:
        self._ensure_indexed()
        seen_files: set[str] = set()
        for idx in self._indexes or []:
            rel = idx.path.relative_to(self.repo_path).as_posix()
            file_id = f"file:{rel}"
            if file_id not in seen_files:
                seen_files.add(file_id)
                yield file_id, {"kind": "file", "file": rel, "module": idx.module}
            for qualname, start, end, kind in idx.functions:
                attrs = {
                    "kind": kind,
                    "file": rel,
                    "module": idx.module,
                    "lineno": start,
                    "endlineno": end,
                    "qualname": qualname,
                }
                self._defs[qualname] = attrs
                yield qualname, attrs

    def iter_edges(self) -> Iterator[tuple[str, str, dict[str, Any]]]:
        self._ensure_indexed()
        # containment: symbol ↔ file (both directions, same layer)
        for qualname, attrs in self._defs.items():
            file_id = f"file:{attrs['file']}"
            yield qualname, file_id, {"layer": "contains"}
            yield file_id, qualname, {"layer": "contains"}
        # call edges
        for idx in self._indexes or []:
            for caller, callee_name, is_attribute in idx.call_sites:
                target = self._resolve(idx, callee_name, is_attribute)
                if target is None:
                    self.unresolved_calls += 1
                    continue
                yield caller, target, {"layer": "call"}

    # -------------------------------------------------------------- indexing

    def _ensure_indexed(self) -> None:
        if self._indexes is not None:
            return
        indexes: list[_FileIndex] = []
        for file in self._iter_python_files():
            idx = self._parse_file(file)
            if idx is None:
                continue
            indexes.append(idx)
            for qualname, *_ in idx.functions:
                basename = qualname.rsplit(".", 1)[-1]
                self._by_basename[basename].append(qualname)
        self._indexes = indexes

    def _iter_python_files(self) -> Iterator[Path]:
        for path in self.repo_path.rglob("*.py"):
            parts = set(path.relative_to(self.repo_path).parts)
            if parts & _IGNORED_DIRS:
                continue
            yield path

    def _parse_file(self, path: Path) -> _FileIndex | None:
        try:
            source = path.read_bytes()
        except OSError:
            return None
        tree = self._parser.parse(source)
        module = _module_name(path, self.repo_path)
        idx = _FileIndex(module=module, path=path)
        _collect(tree.root_node, scope=(), module=module, idx=idx)
        return idx

    # ----------------------------------------------------------- resolution

    def _resolve(self, idx: _FileIndex, callee_name: str, is_attribute: bool) -> str | None:
        # 1. import alias in this file
        if callee_name in idx.imports:
            target = idx.imports[callee_name]
            if target in self._defs:
                return target
            # imported name might itself be a module — try common attrs later
        # 2. same module
        same_module = f"{idx.module}.{callee_name}"
        if same_module in self._defs:
            return same_module
        # 3. repo-wide unique basename
        candidates = self._by_basename.get(callee_name, [])
        if len(candidates) == 1:
            return candidates[0]
        # 4. attribute calls: if unique basename matches a method, use it
        if is_attribute and len(candidates) == 1:
            return candidates[0]
        return None


# --------------------------------------------------------------------- walk


def _collect(node: Node, scope: tuple[str, ...], module: str, idx: _FileIndex) -> None:
    """Depth-first walk that fills in `idx` in-place."""
    t = node.type
    if t == "import_statement":
        _record_import(node, idx, from_module=None)
        return
    if t == "import_from_statement":
        from_node = node.child_by_field_name("module_name")
        from_module = _dotted(from_node) if from_node else None
        _record_import(node, idx, from_module=from_module)
        return
    if t == "class_definition":
        name_node = node.child_by_field_name("name")
        if name_node is None:
            return
        name = name_node.text.decode()
        body = node.child_by_field_name("body")
        if body is not None:
            for child in body.children:
                _collect(child, (*scope, name), module, idx)
        return
    if t == "function_definition":
        name_node = node.child_by_field_name("name")
        if name_node is None:
            return
        name = name_node.text.decode()
        qualname = ".".join((module, *scope, name))
        kind = "method" if scope else "function"
        idx.functions.append((qualname, node.start_point[0] + 1, node.end_point[0] + 1, kind))
        body = node.child_by_field_name("body")
        if body is not None:
            _find_calls(body, qualname, idx)
        # nested defs still get walked for inner functions
        if body is not None:
            for child in body.children:
                _collect(child, (*scope, name), module, idx)
        return
    for child in node.children:
        _collect(child, scope, module, idx)


def _find_calls(node: Node, caller_qualname: str, idx: _FileIndex) -> None:
    if node.type == "call":
        func = node.child_by_field_name("function")
        if func is not None:
            name, is_attr = _call_target(func)
            if name:
                idx.call_sites.append((caller_qualname, name, is_attr))
        # still traverse arguments (may contain nested calls)
        for child in node.children:
            if child.type != "argument_list":
                continue
            _find_calls(child, caller_qualname, idx)
        args = node.child_by_field_name("arguments")
        if args is not None:
            for child in args.children:
                _find_calls(child, caller_qualname, idx)
        return
    # don't cross into nested function_definitions — they get their own scope
    if node.type == "function_definition":
        return
    for child in node.children:
        _find_calls(child, caller_qualname, idx)


def _call_target(node: Node) -> tuple[str | None, bool]:
    if node.type == "identifier":
        return node.text.decode(), False
    if node.type == "attribute":
        attr = node.child_by_field_name("attribute")
        if attr is not None and attr.type == "identifier":
            return attr.text.decode(), True
    return None, False


def _record_import(node: Node, idx: _FileIndex, *, from_module: str | None) -> None:
    for child in node.children:
        if child.type == "dotted_name":
            name = _dotted(child)
            if name:
                if from_module is not None:
                    target = f"{from_module}.{name}"
                    idx.imports[name.rsplit(".", 1)[-1]] = target
                else:
                    idx.imports[name.rsplit(".", 1)[-1]] = name
        elif child.type == "aliased_import":
            actual = child.child_by_field_name("name")
            alias = child.child_by_field_name("alias")
            if actual is None or alias is None:
                continue
            actual_name = _dotted(actual)
            alias_name = alias.text.decode()
            if from_module is not None:
                idx.imports[alias_name] = f"{from_module}.{actual_name}"
            else:
                idx.imports[alias_name] = actual_name


def _dotted(node: Node) -> str:
    return node.text.decode()


# -------------------------------------------------------------- module name


def _module_name(file: Path, repo_root: Path) -> str:
    """Best-effort ``pkg.sub.module`` name derived from filesystem layout.

    If the file participates in a Python package (``__init__.py`` chain), use
    that chain. Otherwise fall back to the full repo-relative path — pytest
    layouts typically omit ``__init__.py`` under ``tests/`` and we still need
    unique qualnames across sibling test directories.
    """
    rel = file.relative_to(repo_root)
    parts = [rel.stem]
    parent = file.parent
    had_init = False
    while parent != repo_root and parent.parent != parent:
        if (parent / "__init__.py").exists():
            parts.append(parent.name)
            parent = parent.parent
            had_init = True
        else:
            break
    if had_init:
        return ".".join(reversed(parts))
    # No package chain — use the full relative path so test files that share
    # a basename across directories don't collide.
    rel_parts = list(rel.with_suffix("").parts)
    # Drop a leading "src" convention if present (mirrors diff parser).
    if rel_parts and rel_parts[0] == "src":
        rel_parts = rel_parts[1:]
    return ".".join(rel_parts)


_IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "build",
    "dist",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".eggs",
}
