# -*- coding: utf-8 -*-
"""Pytest configuration and Rhino/.NET boundary stubs for CPython worker tests.

Only the five Rhino/Grasshopper/.NET boundary namespaces (``System``, ``GhPython``,
``Grasshopper``, ``Rhino``, and ``ladybug_rhino``) are stubbed here. Upstream
Passive House packages (``honeybee``, ``honeybee_energy``, ``honeybee_ph``,
``honeybee_phhvac``, ``honeybee_ph_standards``, ``honeybee_ph_utils``, ``PHX``,
``ph_units``, and ``ph_gh_component_io``) are NEVER stubbed so tests exercise the
real cross-repo contracts.
"""

from __future__ import annotations

import sys
import types
from typing import Any

import pytest


def _ensure_module(name: str, is_package: bool = False) -> types.ModuleType:
    mod = sys.modules.get(name)
    if mod is None:
        mod = types.ModuleType(name)
        if is_package:
            mod.__path__ = []  # type: ignore[attr-defined]
        sys.modules[name] = mod
    return mod


def _install_rhino_boundary_stubs() -> None:
    """Install lightweight pure-Python stand-ins for Rhino/.NET modules."""

    # -- System (.NET) ------------------------------------------------------------------
    system_mod = _ensure_module("System", is_package=True)
    system_mod.Object = object  # type: ignore[attr-defined]
    system_mod.Double = float  # type: ignore[attr-defined]
    system_mod.String = str  # type: ignore[attr-defined]

    system_collections = _ensure_module("System.Collections", is_package=True)
    system_generic = _ensure_module("System.Collections.Generic")
    system_generic.List = list  # type: ignore[attr-defined]
    system_collections.Generic = system_generic  # type: ignore[attr-defined]
    system_mod.Collections = system_collections  # type: ignore[attr-defined]

    system_drawing = _ensure_module("System.Drawing", is_package=True)

    class _Color(types.ModuleType):
        def __init__(self, name: str = "System.Drawing.Color") -> None:
            super().__init__(name)
            self.R = 0
            self.G = 0
            self.B = 0
            self.A = 255

        def __call__(self, r: int = 0, g: int = 0, b: int = 0, a: int = 255) -> "_Color":
            inst = _Color()
            inst.R, inst.G, inst.B, inst.A = r, g, b, a
            return inst

        def FromArgb(self, *args: int) -> "_Color":
            if len(args) == 3:
                return self(args[0], args[1], args[2])
            if len(args) == 4:
                return self(args[1], args[2], args[3], args[0])
            return self()

    color_mod = _Color("System.Drawing.Color")
    sys.modules["System.Drawing.Color"] = color_mod
    system_drawing.Color = color_mod  # type: ignore[attr-defined]
    system_mod.Drawing = system_drawing  # type: ignore[attr-defined]

    # -- GhPython -----------------------------------------------------------------------
    ghpython_mod = _ensure_module("GhPython", is_package=True)
    ghpython_comp = _ensure_module("GhPython.Component")
    # -- Only the hints Rhino 8 really has: there is no NewIntHint or NewBoolHint. Use Hints.GH_IntegerHint_CS
    # -- and Hints.GH_BooleanHint_CS: a missing name breaks the import of every component.
    for comp_hint in ("NoChangeHint", "NewFloatHint", "NewStrHint"):
        setattr(ghpython_comp, comp_hint, type(comp_hint, (object,), {}))
    ghpython_mod.Component = ghpython_comp  # type: ignore[attr-defined]

    # -- Grasshopper --------------------------------------------------------------------
    gh_mod = _ensure_module("Grasshopper", is_package=True)

    class _DataTree:
        def __class_getitem__(cls, _item: Any) -> type["_DataTree"]:
            return cls

        def __init__(self) -> None:
            self._branches: dict[Any, list[Any]] = {}

        def Add(self, item: Any, path: Any = None) -> None:
            self._branches.setdefault(path, []).append(item)

        def AddRange(self, items: Any, path: Any = None) -> None:
            self._branches.setdefault(path, []).extend(items)

        @property
        def Branches(self) -> list[list[Any]]:
            return list(self._branches.values())

        @property
        def BranchCount(self) -> int:
            return len(self._branches)

    gh_mod.DataTree = _DataTree  # type: ignore[attr-defined]

    gh_kernel = _ensure_module("Grasshopper.Kernel", is_package=True)
    gh_kernel_data = _ensure_module("Grasshopper.Kernel.Data")

    class _GH_Path:
        def __init__(self, *indices: int) -> None:
            self.indices = indices

        def __hash__(self) -> int:
            return hash(self.indices)

        def __eq__(self, other: object) -> bool:
            return isinstance(other, _GH_Path) and self.indices == other.indices

    gh_kernel_data.GH_Path = _GH_Path  # type: ignore[attr-defined]

    gh_kernel_params = _ensure_module("Grasshopper.Kernel.Parameters", is_package=True)
    gh_kernel_hints = _ensure_module("Grasshopper.Kernel.Parameters.Hints")
    for hint_name in (
        "GH_BooleanHint_CS",
        "GH_DoubleHint_CS",
        "GH_IntegerHint_CS",
        "GH_NullHint",
        "GH_StringHint_CS",
    ):
        setattr(gh_kernel_hints, hint_name, type(hint_name, (object,), {}))

    gh_kernel_params.Hints = gh_kernel_hints  # type: ignore[attr-defined]
    gh_kernel.Data = gh_kernel_data  # type: ignore[attr-defined]
    gh_kernel_types = _ensure_module("Grasshopper.Kernel.Types")
    gh_kernel_types.IGH_Goo = object  # type: ignore[attr-defined]
    gh_kernel.Types = gh_kernel_types  # type: ignore[attr-defined]
    gh_kernel.Parameters = gh_kernel_params  # type: ignore[attr-defined]
    gh_mod.Kernel = gh_kernel  # type: ignore[attr-defined]

    # -- Rhino --------------------------------------------------------------------------
    rhino_mod = _ensure_module("Rhino", is_package=True)
    rhino_geom = _ensure_module("Rhino.Geometry")
    for geom_name in ("Brep", "Interval", "LineCurve", "Plane", "Point3d", "Vector3d"):
        setattr(rhino_geom, geom_name, type(geom_name, (object,), {}))
    rhino_mod.Geometry = rhino_geom  # type: ignore[attr-defined]

    # -- ladybug_rhino ------------------------------------------------------------------
    # ladybug_rhino executes Rhino/RhinoDoc calls on import; stub only its Rhino-facing
    # submodules so pure-Python honeybee / ladybug_geometry stay real.
    lbr_mod = _ensure_module("ladybug_rhino", is_package=True)

    lbr_config = _ensure_module("ladybug_rhino.config")
    lbr_config.tolerance = 0.01  # type: ignore[attr-defined]
    lbr_config.angle_tolerance = 1.0  # type: ignore[attr-defined]
    lbr_config.conversion_to_meters = lambda: 1.0  # type: ignore[attr-defined]
    lbr_config.units_abbreviation = "m"  # type: ignore[attr-defined]
    lbr_mod.config = lbr_config  # type: ignore[attr-defined]

    lbr_color = _ensure_module("ladybug_rhino.color")
    lbr_color.color_to_color = lambda c, *_a, **_kw: c  # type: ignore[attr-defined]
    lbr_mod.color = lbr_color  # type: ignore[attr-defined]

    lbr_fromgeom = _ensure_module("ladybug_rhino.fromgeometry")
    for fn_name in (
        "from_face3d",
        "from_face3d_to_wireframe",
        "from_face3ds_to_colored_mesh",
        "from_linesegment3d",
        "from_mesh3d",
        "from_plane",
        "from_point3d",
        "from_polyline3d",
        "from_vector3d",
    ):
        setattr(lbr_fromgeom, fn_name, lambda obj, *_a, **_kw: obj)
    lbr_mod.fromgeometry = lbr_fromgeom  # type: ignore[attr-defined]

    lbr_togeom = _ensure_module("ladybug_rhino.togeometry")
    for fn_name in (
        "to_face3d",
        "to_joined_gridded_mesh3d",
        "to_linesegment3d",
        "to_mesh3d",
        "to_plane",
        "to_point3d",
        "to_polyline3d",
        "to_vector2d",
        "to_vector3d",
    ):
        setattr(lbr_togeom, fn_name, lambda obj, *_a, **_kw: obj)
    lbr_mod.togeometry = lbr_togeom  # type: ignore[attr-defined]

    lbr_fromobj = _ensure_module("ladybug_rhino.fromobjects")
    lbr_fromobj.legend_objects = lambda obj, *_a, **_kw: [obj]  # type: ignore[attr-defined]
    lbr_mod.fromobjects = lbr_fromobj  # type: ignore[attr-defined]

    lbr_gh = _ensure_module("ladybug_rhino.grasshopper")
    lbr_gh.de_objectify_output = lambda obj: obj  # type: ignore[attr-defined]
    lbr_gh.objectify_output = lambda label, objs: objs  # type: ignore[attr-defined]
    lbr_mod.grasshopper = lbr_gh  # type: ignore[attr-defined]

    lbr_intersect = _ensure_module("ladybug_rhino.intersect")
    lbr_intersect.intersect_mesh_rays = lambda *_a, **_kw: []  # type: ignore[attr-defined]
    lbr_mod.intersect = lbr_intersect  # type: ignore[attr-defined]

    lbr_text = _ensure_module("ladybug_rhino.text")
    lbr_text.text_objects = lambda *_a, **_kw: []  # type: ignore[attr-defined]
    lbr_mod.text = lbr_text  # type: ignore[attr-defined]

    # -- lbt_recipes (optional Radiance CLI host check imported by honeybee_ph_utils.sky_matrix)
    # Stubbed only when not installed so CI does not have to pull the OpenStudio binary wheel.
    if "lbt_recipes" not in sys.modules:
        try:
            import importlib.util

            has_lbt_recipes = importlib.util.find_spec("lbt_recipes") is not None
        except Exception:
            has_lbt_recipes = False
        if not has_lbt_recipes:
            lbt_recipes_mod = _ensure_module("lbt_recipes", is_package=True)
            lbt_recipes_ver = _ensure_module("lbt_recipes.version")
            lbt_recipes_ver.check_radiance_date = lambda *_a, **_kw: None  # type: ignore[attr-defined]
            lbt_recipes_mod.version = lbt_recipes_ver  # type: ignore[attr-defined]


_install_rhino_boundary_stubs()


class FakeIGH:
    """Minimal test double for ``gh_io.IGH`` capturing GH warnings/errors/remarks."""

    def __init__(self, unit_system: str = "M") -> None:
        self.unit_system = unit_system
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.remarks: list[str] = []
        self.solve_key = "document:component:1"

    def warning(self, msg: str) -> None:
        self.warnings.append(str(msg))

    def error(self, msg: str) -> None:
        self.errors.append(str(msg))

    def remark(self, msg: str) -> None:
        self.remarks.append(str(msg))

    def get_rhino_unit_system_name(self) -> str:
        return self.unit_system

    def component_solve_key(self) -> str:
        return self.solve_key

    def get_rhino_areas_unit_name(self) -> str:
        return "{}2".format(self.unit_system)

    def get_rhino_volume_unit_name(self) -> str:
        return "{}3".format(self.unit_system)


@pytest.fixture
def fake_igh() -> FakeIGH:
    return FakeIGH()
