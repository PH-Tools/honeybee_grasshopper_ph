# /// script
# requires-python = ">=3.9"
# ///
"""Rhino 8 ScriptEditor (Python 3) only. Replay a shared Ventilation System in the native GH1 fixture.

Shared collections v2, phase 04 (PH-Tools/honeybee_ph#211). The worktree's Ventilator, Create
Ventilation System and Add Mech Systems user objects are placed into the Thermal Bridges
fixture, between Add Thermal Bridges and Bldg Segment, and every saved component then runs the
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
PLACED = ("HBPH - Ventilator", "HBPH - Create Ventilation System", "HBPH - Add Mech Systems")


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
import honeybee_phhvac.ventilation, os
assert os.path.realpath(honeybee_phhvac.ventilation.__file__).startswith(os.path.realpath(root) + os.sep)
def held(x):
    return [r.properties.ph_hvac.ventilation_system for r in x.rooms]
for x in (m, b, loaded):
    per = held(x)
    # -- One object, except after HB Move: each HB Room moves its own equal copy (relinked on save)
    assert len(per) == 4 and all(s is per[0] or (x is b and s.has_same_configuration(per[0])) for s in per), per
    s = per[0]
    assert s.is_read_only and s.identifier == ident, (s.identifier, ident)
    assert s.ventilation_unit.sensible_heat_recovery == sensible
    assert len(s.supply_ducting) == 1 and len(s.exhaust_ducting) == 1
    assert len(x.properties.ph_hvac.ventilation_systems) == 1
# -- HB Move moves the shared system's ducts once, by the HB Rooms' own move
shift = b.rooms[0].center.x - m.rooms[0].center.x
duct_shift = held(b)[0].supply_ducting[0].segments[0].geometry.p.x - held(m)[0].supply_ducting[0].segments[0].geometry.p.x
assert abs(duct_shift - shift) < 1e-9, (duct_shift, shift)
assert held(m)[0].durable_dict()["supply_ducting"][0]["identifier"] == duct_id
assert all(r.properties.ph_hvac.ventilation_system is None for r in upstream)  # -- Add Thermal Bridges output unchanged
data = json.loads(open(path).read())
assert [d["identifier"] for d in data["properties"]["ph_hvac"]["ventilation_systems"]] == [ident]
assert all(r["properties"]["ph_hvac"]["ventilation_system_id"] == ident for r in data["rooms"])
try:
    held(m)[0].ventilation_unit.sensible_heat_recovery = 0.1
    raise AssertionError("Ventilation System edit was not refused")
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
    ventilator, create, add = [place(doc, name) for name in PLACED]
    port(create.Params.Input, "vent_unit_").AddSource(list(ventilator.Params.Output)[-1])
    port(add.Params.Input, "_ventilation_system").AddSource(list(create.Params.Output)[-1])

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
    lenient_solve(doc, (ventilator, create, add))  # -- Every script compiles its saved code once
    for old in Path(folder).glob("*.hbjson"):
        old.unlink()

    engine, scope = tb.isolated_engine()
    for component in scripts + [ventilator, create, add]:
        tb.bind(component, engine)
    sensible = port(ventilator.Params.Input, "sensible_hr_")

    identifiers = []
    for i, (text, value) in enumerate((("0.75", 0.75), ("0.8", 0.8), ("0.75", 0.75))):
        set_text(sensible, text)
        tb.solve(doc, full=i == 0)  # -- First on the worktree packages everywhere, then partial solves
        (path,) = Path(folder).glob("*.hbjson")
        tb.read_models(nodes, scope)
        scope.SetVariable("created", list(create.Params.Output)[-1].VolatileData.get_Branch(0)[0].Value)
        identifiers.append(
            (
                str(engine.Execute("created.identifier", scope)),
                str(engine.Execute("created.supply_ducting[0].identifier", scope)),
            )
        )
        scope.SetVariable("ident", identifiers[-1][0])
        scope.SetVariable("duct_id", identifiers[-1][1])
        scope.SetVariable("sensible", value)
        scope.SetVariable("path", str(path))
        upstream = tb.List[tb.System.Object]()  # -- A .NET list: a Python list would cross into IronPython as a proxy
        for goo in add_tb.Params.Output[1].VolatileData.AllData(True):
            upstream.Add(goo.Value)
        scope.SetVariable("upstream", upstream)
        run_check(engine, scope)
        print("PASS | sensible HR {} | one shared system on 4 HB Rooms, Model, Move, file".format(text))
    assert len(set(identifiers)) == 1, identifiers
    print("PASS | Create Ventilation System kept its and its default ducts' identifiers across 3 recomputes")

    # -- A held, stale system meets its edited recompute: writing the HB Model is refused.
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
    set_text(sensible, "0.8")
    doc.NewSolution(False)
    errors = [str(e) for o in doc.Objects for e in o.RuntimeMessages(GH_RuntimeMessageLevel.Error)]
    assert any("Two different Ventilation Systems" in e for e in errors), errors
    assert path.read_bytes() == before
    print("PASS | Data Dam | stale system conflicts with its recompute, prior file intact")


if __name__ == "__main__":
    tb.run_fixture(replay)
