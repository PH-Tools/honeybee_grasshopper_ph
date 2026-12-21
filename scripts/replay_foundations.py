# /// script
# requires-python = ">=3.9"
# ///
"""Rhino 8 ScriptEditor (Python 3) only. Replay Create and Add Foundations in the native GH1 fixture.

Shared collections v2, phase 03 (PH-Tools/honeybee_ph#208). The worktree's Create Foundation
and Add Foundations user objects are placed into the Thermal Bridges fixture, between Add
Thermal Bridges and Bldg Segment, and every saved component then runs the worktree packages
in a private IronPython engine (see replay_thermal_bridges.py). Run it only in a disposable
Rhino with one empty, unsaved document in metres and no Grasshopper definitions open.
"""

import importlib.util
import json
from pathlib import Path

import Grasshopper as gh
from Grasshopper.Kernel import GH_RuntimeMessageLevel
from Grasshopper.Kernel.Special import GH_BooleanToggle, GH_Panel

_SPEC = importlib.util.spec_from_file_location(
    "replay_tb", str(Path(__file__).resolve().parent / "replay_thermal_bridges.py")
)
tb = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tb)

USER_OBJECTS = tb.ROOT / "honeybee_grasshopper_ph" / "honeybee_grasshopper_ph" / "user_objects"


def place(doc, name):
    component = gh.Kernel.GH_UserObject(str(USER_OBJECTS / (name + ".ghuser"))).InstantiateObject()
    component.CreateAttributes()
    doc.AddObject(component, False)
    return component


def port(params, nickname):
    return next(p for p in params if p.NickName == nickname)


def set_text(param, text):
    param.PersistentData.Clear()
    param.PersistentData.Append(gh.Kernel.Types.GH_String(text))
    param.ExpireSolution(False)


CHECK = """
from honeybee_ph_utils.read_only import ReadOnlyError
import honeybee_ph.foundations, os
assert os.path.realpath(honeybee_ph.foundations.__file__).startswith(os.path.realpath(root) + os.sep)
def held(x):
    return [list(r.properties.ph.ph_foundations) for r in x.rooms]
for x in (m, b, loaded):
    per = held(x)
    assert len(per) == 4 and all(len(p) == 1 and p[0] is per[0][0] for p in per), per
    f = per[0][0]
    assert f.is_read_only and f.identifier == ident, (f.identifier, ident)
    assert (f.floor_slab_area_m2, f.floor_slab_exposed_perimeter_m, f.floor_slab_u_value) == (100.0, 40.0, u_value)
    assert len(x.properties.ph.foundations) == 1
assert held(m)[0][0] is held(b)[0][0]  # -- HB Move keeps the shared Foundation
assert all(r.properties.ph.ph_foundations == [] for r in upstream)  # -- Add Thermal Bridges output unchanged
data = json.loads(open(path).read())
assert [d["identifier"] for d in data["properties"]["ph"]["foundations"]] == [ident]
assert all(r["properties"]["ph"]["ph_foundation_ids"] == [ident] for r in data["rooms"])
try:
    held(m)[0][0].floor_slab_area_m2 = 1.0
    raise AssertionError("Foundation edit was not refused")
except ReadOnlyError:
    pass
"""


def replay(doc, folder):
    scripts = [o for o in doc.Objects if hasattr(o, "Code")]
    nodes = {o.Name: o for o in scripts}
    create = place(doc, "HBPH - Create Foundation")
    add = place(doc, "HBPH - Add Foundations")
    set_text(port(create.Params.Input, "_type"), "3")

    add_tb = nodes["HBPH - Add Thermal Bridges to Rooms"]
    port(add.Params.Input, "_ph_foundations").AddSource(list(create.Params.Output)[-1])
    port(add.Params.Input, "_hb_rooms").AddSource(add_tb.Params.Output[1])
    rooms = list(nodes["HBPH - Bldg Segment"].Params.Input)[-1]
    rooms.RemoveAllSources()
    rooms.AddSource(list(add.Params.Output)[-1])

    directory = GH_Panel()
    directory.CreateAttributes()
    directory.UserText = folder
    doc.AddObject(directory, False)
    nodes["HB Dump Objects"].Params.Input[2].AddSource(directory)
    next(o for o in doc.Objects if isinstance(o, GH_BooleanToggle)).Value = True
    doc.Enabled = True
    tb.solve(doc)  # -- Installed libraries, once, so every script has compiled its saved code
    (path,) = Path(folder).glob("*.hbjson")
    print("Installed libraries ran Create and Add Foundations.")

    engine, scope = tb.isolated_engine()
    for component in scripts + [create, add]:
        tb.bind(component, engine)
    for name, value in (("floor_slab_exposed_perimeter_m", "40"), ("floor_slab_area_m2", "100")):
        set_text(port(create.Params.Input, name), value)
    # -- The slab U-value defaults to None, so a typed 0 the old worker dropped is visible.
    u_value = port(create.Params.Input, "floor_slab_u_value")

    identifiers = []
    for i, (text, value) in enumerate((("0", 0.0), ("0.12", 0.12), ("0", 0.0))):
        set_text(u_value, text)
        tb.solve(doc, full=i == 0)  # -- First on the worktree packages everywhere, then partial solves
        tb.read_models(nodes, scope)
        scope.SetVariable("created", list(create.Params.Output)[-1].VolatileData.get_Branch(0)[0].Value)
        identifiers.append(str(engine.Execute("created.identifier", scope)))
        scope.SetVariable("ident", identifiers[-1])
        scope.SetVariable("u_value", value)
        scope.SetVariable("path", str(path))
        upstream = tb.List[tb.System.Object]()  # -- A .NET list: a Python list would cross into IronPython as a proxy
        for goo in add_tb.Params.Output[1].VolatileData.AllData(True):
            upstream.Add(goo.Value)
        scope.SetVariable("upstream", upstream)
        engine.Execute("import json\n" + CHECK, scope)
        print("PASS | typed slab U-value {} | one read-only Foundation on 4 HB Rooms through HB Model, Move, file".format(text))
    assert len(set(identifiers)) == 1, identifiers
    print("PASS | Create Foundation kept its identifier across 3 recomputes")

    # -- A held, stale Foundation meets its edited recompute: writing the HB Model is refused.
    dam = gh.Instances.ComponentServer.EmitObject(tb.System.Guid("65283518-ad00-49d3-87fb-f76823ebb162"))
    dam.CreateAttributes()
    doc.AddObject(dam, False)
    first, rest = tb.partition(doc, list(add.Params.Output)[-1], flatten=True)
    dam.Params.Input[0].AddSource(first)
    rooms.RemoveAllSources()
    rooms.AddSource(dam.Params.Output[0])
    rooms.AddSource(rest)
    mode = dam.GetType().GetProperty("Mode", tb.FLAGS)
    mode.SetValue(dam, tb.System.Enum.Parse(mode.PropertyType, "Always"))
    tb.solve(doc)
    mode.SetValue(dam, tb.System.Enum.Parse(mode.PropertyType, "Never"))
    before = path.read_bytes()
    set_text(u_value, "0.12")
    doc.NewSolution(False)
    errors = [str(e) for o in doc.Objects for e in o.RuntimeMessages(GH_RuntimeMessageLevel.Error)]
    assert any("share the identifier" in e for e in errors), errors
    assert path.read_bytes() == before
    print("PASS | Data Dam | stale Foundation conflicts with its recompute, prior file intact")


if __name__ == "__main__":
    tb.run_fixture(replay)
