# -*- coding: utf-8 -*-
"""Import-smoke tests for every GHCompo_* worker module under ``honeybee_ph_rhino``."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
GH_COMPO_IO_ROOT = REPO_ROOT / "honeybee_ph_rhino" / "gh_compo_io"


def _discover_worker_modules() -> list[str]:
    modules: list[str] = []
    for path in sorted(GH_COMPO_IO_ROOT.rglob("*.py")):
        if path.name == "__init__.py":
            continue
        rel = path.relative_to(REPO_ROOT).with_suffix("")
        modules.append(".".join(rel.parts))
    return modules


WORKER_MODULES = _discover_worker_modules()


def test_gh_compo_io_package_imports_cleanly() -> None:
    """Top-level ``honeybee_ph_rhino.gh_compo_io`` re-exports all workers without error."""
    pkg = importlib.import_module("honeybee_ph_rhino.gh_compo_io")
    assert hasattr(pkg, "GHCompo_BuildingSegment")
    assert len(WORKER_MODULES) >= 80, f"Expected >= 80 worker modules, discovered {len(WORKER_MODULES)}"


@pytest.mark.parametrize("module_name", WORKER_MODULES)
def test_worker_module_imports(module_name: str) -> None:
    """Every GHCompo worker imports cleanly against real upstream honeybee_ph / PHX."""
    mod = importlib.import_module(module_name)
    assert mod is not None
