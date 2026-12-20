# -*- coding: utf-8 -*-
"""Static AST guards for IronPython 2.7 compatibility and reflection safety."""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RHINO_PKG_ROOT = REPO_ROOT / "honeybee_ph_rhino"
GH_COMPO_IO_ROOT = RHINO_PKG_ROOT / "gh_compo_io"


def _iter_ipy27_files() -> list[Path]:
    """Return every shipped IronPython 2.7 module under ``honeybee_ph_rhino/``.

    Excludes ``honeybee_ph_rhino/scripts/``, which runs as a CPython 3 subprocess.
    """
    files = []
    for path in sorted(RHINO_PKG_ROOT.rglob("*.py")):
        rel = path.relative_to(RHINO_PKG_ROOT)
        if rel.parts[0] == "scripts":
            continue
        files.append(path)
    return files


def _build_parent_map(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _is_inside_try(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    cur = node
    while cur in parents:
        cur = parents[cur]
        if isinstance(cur, ast.Try):
            return True
    return False


def find_ipy27_violations(source: str, label: str) -> list[str]:
    """Return human-readable IronPython 2.7 AST violations for a single Python source string."""
    tree = ast.parse(source, filename=label)
    parents = _build_parent_map(tree)
    violations: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            violations.append(f"{label}:{node.lineno}: f-string is invalid in IronPython 2.7; use '{{}}'.format(...)")
        elif isinstance(node, ast.NamedExpr):
            violations.append(f"{label}:{node.lineno}: walrus operator (:=) is invalid in IronPython 2.7")
        elif hasattr(ast, "Match") and isinstance(node, ast.Match):
            violations.append(f"{label}:{node.lineno}: match/case is invalid in IronPython 2.7")
        elif isinstance(node, ast.AnnAssign):
            violations.append(
                f"{label}:{node.lineno}: variable annotation is invalid in IronPython 2.7; use '# type:' comment"
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns is not None:
                violations.append(
                    f"{label}:{node.lineno}: return annotation on '{node.name}' is invalid in IronPython 2.7; "
                    "use '# type:' comment"
                )
            all_args = (
                list(node.args.args)
                + list(node.args.kwonlyargs)
                + ([node.args.vararg] if node.args.vararg else [])
                + ([node.args.kwarg] if node.args.kwarg else [])
            )
            for arg in all_args:
                if arg.annotation is not None:
                    violations.append(
                        f"{label}:{node.lineno}: argument annotation on '{node.name}.{arg.arg}' is invalid in "
                        "IronPython 2.7; use '# type:' comment"
                    )
        elif isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top == "pathlib":
                    violations.append(f"{label}:{node.lineno}: pathlib is unavailable in IronPython 2.7; use os.path")
                elif top == "typing" and not _is_inside_try(node, parents):
                    violations.append(
                        f"{label}:{node.lineno}: bare typing import crashes in IronPython 2.7; "
                        "wrap in 'try: ... except ImportError: pass'"
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            top = node.module.split(".")[0]
            if top == "pathlib":
                violations.append(f"{label}:{node.lineno}: pathlib is unavailable in IronPython 2.7; use os.path")
            elif top == "typing" and not _is_inside_try(node, parents):
                violations.append(
                    f"{label}:{node.lineno}: bare typing import crashes in IronPython 2.7; "
                    "wrap in 'try: ... except ImportError: pass'"
                )

    return violations


def _iter_calls_vars_or_dir(iter_node: ast.AST) -> bool:
    """True when a for-loop iterable calls ``vars(...)`` or ``dir(...)`` (optionally ``.keys()``/``.items()``)."""
    node = iter_node
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("keys", "items"):
        node = node.func.value
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("vars", "dir")


def find_unsafe_reflection_violations(source: str, label: str) -> list[str]:
    """Detect ``for attr in vars(obj)/dir(obj): ... getattr(self, attr)`` without a default."""
    tree = ast.parse(source, filename=label)
    violations: list[str] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.For):
            continue
        if not _iter_calls_vars_or_dir(node.iter):
            continue
        loop_var_names = {n.id for n in ast.walk(node.target) if isinstance(n, ast.Name)}

        for child in ast.walk(node):
            if not isinstance(child, ast.Call):
                continue
            if not (isinstance(child.func, ast.Name) and child.func.id == "getattr"):
                continue
            if len(child.args) == 2 and not child.keywords:
                obj_arg, attr_arg = child.args
                if (
                    isinstance(obj_arg, ast.Name)
                    and obj_arg.id == "self"
                    and isinstance(attr_arg, ast.Name)
                    and attr_arg.id in loop_var_names
                ):
                    violations.append(
                        f"{label}:{child.lineno}: unguarded getattr(self, {attr_arg.id}) inside "
                        "vars()/dir() loop breaks whenever upstream adds a new attribute (#109). "
                        "Assign attributes explicitly instead."
                    )

    return violations


def test_ironpython_27_syntax_compatibility() -> None:
    """Enforce IronPython 2.7 rules across all Rhino-loaded ``honeybee_ph_rhino/`` code."""
    ipy_files = _iter_ipy27_files()
    assert len(ipy_files) >= 80, "Expected >= 80 IronPython modules under honeybee_ph_rhino/"

    violations: list[str] = []
    for path in ipy_files:
        rel = str(path.relative_to(REPO_ROOT))
        violations.extend(find_ipy27_violations(path.read_text(encoding="utf-8"), rel))

    assert not violations, "IronPython 2.7 compatibility violations found:\n" + "\n".join(violations)


def test_no_unguarded_reflection_on_upstream_models() -> None:
    """Ban ``for attr in vars(obj)/dir(obj): ... getattr(self, attr)`` without a default (#109)."""
    worker_files = sorted(GH_COMPO_IO_ROOT.rglob("*.py"))
    assert len(worker_files) >= 80, "Expected >= 80 worker files under gh_compo_io/"

    violations: list[str] = []
    for path in worker_files:
        rel = str(path.relative_to(REPO_ROOT))
        violations.extend(find_unsafe_reflection_violations(path.read_text(encoding="utf-8"), rel))

    assert not violations, "Unsafe reflection pattern(s) found:\n" + "\n".join(violations)


def test_static_guards_detect_real_violations() -> None:
    """Self-test proving both AST guards fail on real IPy2.7 and #109-style reflection regressions."""
    bad_ipy = "from typing import List\n" "from pathlib import Path\n" "def foo(x: int) -> str:\n" "    return f'{x}'\n"
    ipy_hits = find_ipy27_violations(bad_ipy, "synthetic.py")
    assert any("bare typing import" in h for h in ipy_hits)
    assert any("pathlib" in h for h in ipy_hits)
    assert any("argument annotation" in h for h in ipy_hits)
    assert any("return annotation" in h for h in ipy_hits)
    assert any("f-string" in h for h in ipy_hits)

    bad_reflection = (
        "def _create(self, obj):\n"
        "    for attr_name in vars(obj).keys():\n"
        "        setattr(obj, attr_name, getattr(self, attr_name))\n"
    )
    refl_hits = find_unsafe_reflection_violations(bad_reflection, "synthetic.py")
    assert len(refl_hits) == 1
    assert "unguarded getattr(self, attr_name)" in refl_hits[0]
