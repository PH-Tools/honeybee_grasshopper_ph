# /// script
# requires-python = ">=3.9"
# ///
"""Rhino 8 ScriptEditor (Python 3) only. Replay a shared PV array in the native GH1 fixture.

Shared collections v2, phase 06 (PH-Tools/honeybee_ph#215). The worktree's Create PV System
and Add Renewable Energy Devices user objects are placed into the Thermal Bridges fixture, between Add Thermal Bridges and Bldg Segment, and every saved component then runs the
worktree packages in a private IronPython engine (see replay_thermal_bridges.py). Run it only in
a disposable Rhino with one empty, unsaved document in metres and no Grasshopper definitions open.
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
PLACED = ("HBPH - Create PV System", "HBPH - Add Renewable Energy Devices")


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
import honeybee_phhvac.renewable_devices, os
assert os.path.realpath(honeybee_phhvac.renewable_devices.__file__).startswith(os.path.realpath(root) + os.sep)
def held(x):
    return [sorted(r.properties.ph_hvac.renewable_devices) for r in x.rooms]
for x in (m, b, loaded):
    per = held(x)
    assert len(per) == 4 and all(len(p) == 1 for p in per), per
    # -- One object, except after HB Move: each HB Room moves its own equal copy (relinked on save)
    assert all(p[0] is per[0][0] or (x is b and p[0].has_same_configuration(per[0][0])) for p in per), per
    d = per[0][0]
    assert d.is_read_only and d.identifier == ident, (d.identifier, ident)
    assert d.photovoltaic_renewable_energy == kwh and d.array_size == 6.5
    assert all(r.properties.ph_hvac.host is r for r in x.rooms)
    assert len(x.properties.ph_hvac.renewable_devices) == 1
assert all(not r.properties.ph_hvac.renewable_devices for r in upstream)  # -- Add Thermal Bridges output unchanged
data = json.loads(open(path).read())
assert [d["identifier"] for d in data["properties"]["ph_hvac"]["renewable_devices"]] == [ident]
assert all(r["properties"]["ph_hvac"]["renewable_device_ids"] == [ident] for r in data["rooms"])
try:
    held(m)[0][0].photovoltaic_renewable_energy = 1.0
    raise AssertionError("PV array edit was not refused")
except ReadOnlyError:
    pass
"""


def run_check(engine, scope):
    """Run CHECK in the private engine, raising with its IronPython traceback."""
    scope.SetVariable("check_source", CHECK)
    failure = engine.Execute(
        "import json, traceback\ntry:\n    exec(check_source)\n    failure = ''\nexcept Exception:\n"
        "    failure = traceback.format_exc()\nfailure",
        scope,
    )
    if failure:
        raise AssertionError(str(failure))


def lenient_solve(doc, placed):
    """Solve once on the installed libraries. Their v1 workers cannot run the new user objects."""
    doc.NewSolution(True)
    for obj in doc.Objects:
        if obj in placed:
            continue
        for level in (GH_RuntimeMessageLevel.Warning, GH_RuntimeMessageLevel.Error):
            messages = list(obj.RuntimeMessages(level))
            if messages:
                raise RuntimeError("{}: {}".format(obj.NickName, messages))


def replay(doc, folder):
    scripts = [o for o in doc.Objects if hasattr(o, "Code")]
    nodes = {o.Name: o for o in scripts}
    pv, add = [place(doc, name) for name in PLACED]
    set_text(port(pv.Params.Input, "_display_name"), "Roof PV")
    set_text(port(pv.Params.Input, "_array_size"), "6.5")
    port(add.Params.Input, "_renewable_systems").AddSource(list(pv.Params.Output)[-1])

    add_tb = nodes["HBPH - Add Thermal Bridges to Rooms"]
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
    energy = port(pv.Params.Input, "_annual_kWh")
    set_text(energy, "1000")
    lenient_solve(doc, (pv, add))  # -- Every script compiles its saved code once
    for old in Path(folder).glob("*.hbjson"):
        old.unlink()

    engine, scope = tb.isolated_engine()
    for component in scripts + [pv, add]:
        tb.bind(component, engine)

    identifiers = []
    for i, (text, value) in enumerate((("1000", 1000.0), ("600", 600.0), ("1000", 1000.0))):
        set_text(energy, text)
        tb.solve(doc, full=i == 0)  # -- First on the worktree packages everywhere, then partial solves
        (path,) = Path(folder).glob("*.hbjson")
        tb.read_models(nodes, scope)
        scope.SetVariable("created", list(pv.Params.Output)[-1].VolatileData.get_Branch(0)[0].Value)
        identifiers.append(str(engine.Execute("created.identifier", scope)))
        scope.SetVariable("ident", identifiers[-1])
        scope.SetVariable("kwh", value)
        scope.SetVariable("path", str(path))
        upstream = tb.List[tb.System.Object]()  # -- A .NET list: a Python list would cross into IronPython as a proxy
        for goo in add_tb.Params.Output[1].VolatileData.AllData(True):
            upstream.Add(goo.Value)
        scope.SetVariable("upstream", upstream)
        run_check(engine, scope)
        print("PASS | {} kWh/yr | one shared array on 4 HB Rooms, Model, Move, file".format(text))
    assert len(set(identifiers)) == 1, identifiers
    print("PASS | Create PV System kept its identifier across 3 recomputes")

    # -- A held, stale array meets its edited recompute: writing the HB Model is refused.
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
    (path,) = Path(folder).glob("*.hbjson")
    before = path.read_bytes()
    set_text(energy, "3000")
    doc.NewSolution(False)
    errors = [str(e) for o in doc.Objects for e in o.RuntimeMessages(GH_RuntimeMessageLevel.Error)]
    assert any("Two different Renewable Energy Devices" in e for e in errors), errors
    assert path.read_bytes() == before
    print("PASS | Data Dam | stale array conflicts with its recompute, prior file intact")


if __name__ == "__main__":
    tb.run_fixture(replay)
