# /// script
# requires-python = ">=3.9"
# ///
"""Rhino 8 ScriptEditor (Python 3) only. Replay a shared Exhaust Ventilator in the native GH1 fixture.

Shared collections v2, phase 08 (PH-Tools/honeybee_ph#219). The worktree's Create Exhaust Ventilator
and Add Exhaust Ventilator user objects are placed into the Thermal Bridges fixture, between Add
Thermal Bridges and Bldg Segment. Every component then runs the worktree packages in a private
IronPython engine (see replay_thermal_bridges.py). Run it only in a disposable Rhino with one empty,
unsaved document in metres and no Grasshopper definitions open.
"""

import importlib.util
from pathlib import Path

import Grasshopper as gh
from Grasshopper.Kernel import GH_RuntimeMessageLevel
from Grasshopper.Kernel.Special import GH_BooleanToggle, GH_Panel

_SPEC = importlib.util.spec_from_file_location(
    "replay_pv", str(Path(__file__).resolve().parent / "replay_renewables.py")
)
pv = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(pv)
tb = pv.tb

PLACED = ("HBPH - Create Exhaust Ventilator", "HBPH - Add Exhaust Ventilator")

# -- 'pv.run_check' runs this in the private engine.
pv.CHECK = """
from honeybee_ph_utils.read_only import ReadOnlyError
import honeybee_phhvac.ventilation, os
assert os.path.realpath(honeybee_phhvac.ventilation.__file__).startswith(os.path.realpath(root) + os.sep)
def held(x):
    return [sorted(r.properties.ph_hvac.exhaust_vent_devices) for r in x.rooms]
for x in (m, b, loaded):
    per = held(x)
    assert len(per) == 4 and all(len(p) == 1 for p in per), per
    assert all(p[0] is per[0][0] for p in per), per  # -- No geometry, so HB Move keeps one object too
    d = per[0][0]
    assert d.is_read_only and d.identifier == ident, (d.identifier, ident)
    assert type(d).__name__ == class_name and d.display_name == "Fan", d.to_dict()
    assert abs(d.exhaust_flow_rate_m3s - 0.05) < 1e-9, d.to_dict()
    assert (d.quantity, d.annual_runtime_minutes) == (quantity, 60.0), d.to_dict()
    assert isinstance(d.quantity, int) and isinstance(d.annual_runtime_minutes, float), d.to_dict()
    assert all(r.properties.ph_hvac.host is r for r in x.rooms)
    assert len(x.properties.ph_hvac.exhaust_vent_devices) == 1
assert all(not r.properties.ph_hvac.exhaust_vent_devices for r in upstream)  # -- Add Thermal Bridges output unchanged
data = json.loads(open(path).read())
assert [d["identifier"] for d in data["properties"]["ph_hvac"]["exhaust_vent_devices"]] == [ident]
assert all(r["properties"]["ph_hvac"]["exhaust_vent_device_ids"] == [ident] for r in data["rooms"])
try:
    held(m)[0][0].quantity = 5
    raise AssertionError("Exhaust Ventilator edit was not refused")
except ReadOnlyError:
    pass
"""


def replay(doc, folder):
    scripts = [o for o in doc.Objects if hasattr(o, "Code")]
    nodes = {o.Name: o for o in scripts}
    create, add = placed = [pv.place(doc, name) for name in PLACED]
    for nickname, text in (("_name", "Fan"), ("_flow_rate_m3s", "0.05"), ("_annual_runtime_minutes", "60")):
        pv.set_text(pv.port(create.Params.Input, nickname), text)
    device_type = pv.port(create.Params.Input, "_type")
    quantity = pv.port(create.Params.Input, "_quantity")

    add_tb = nodes["HBPH - Add Thermal Bridges to Rooms"]
    pv.port(add.Params.Input, "_hb_rooms").AddSource(add_tb.Params.Output[1])
    pv.port(add.Params.Input, "_exhaust_vent_devices").AddSource(list(create.Params.Output)[-1])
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
    pv.set_text(device_type, "3-User Defined")
    pv.set_text(quantity, "3")
    pv.lenient_solve(doc, placed)  # -- Every script compiles its saved code once
    for old in Path(folder).glob("*.hbjson"):
        old.unlink()

    engine, scope = tb.isolated_engine()
    for component in scripts + placed:
        tb.bind(component, engine)

    identifiers = []
    cases = (
        ("3-User Defined", "3", "ExhaustVentUserDefined"),
        ("1-Dryer", "1", "ExhaustVentDryer"),
        ("2-Kitchen Hood", "0", "ExhaustVentKitchenHood"),
        ("3-User Defined", "3", "ExhaustVentUserDefined"),
    )
    for i, (type_text, count, class_name) in enumerate(cases):
        pv.set_text(device_type, type_text)
        pv.set_text(quantity, count)
        tb.solve(doc, full=i == 0)  # -- First on the worktree packages everywhere, then partial solves
        (path,) = Path(folder).glob("*.hbjson")
        tb.read_models(nodes, scope)
        scope.SetVariable("created", list(create.Params.Output)[-1].VolatileData.get_Branch(0)[0].Value)
        identifiers.append(str(engine.Execute("created.identifier", scope)))
        scope.SetVariable("ident", identifiers[-1])
        scope.SetVariable("class_name", class_name)
        scope.SetVariable("quantity", int(count))
        scope.SetVariable("path", str(path))
        upstream = tb.List[tb.System.Object]()  # -- A .NET list: a Python list would cross into IronPython as a proxy
        for goo in add_tb.Params.Output[1].VolatileData.AllData(True):
            upstream.Add(goo.Value)
        scope.SetVariable("upstream", upstream)
        pv.run_check(engine, scope)
        print("PASS | {} x {} | one shared device on 4 HB Rooms, Model, Move, file".format(count, type_text))
    assert len(set(identifiers)) == 1, identifiers
    print("PASS | Create Exhaust Ventilator kept its identifier across {} recomputes".format(len(cases)))

    # -- A held, stale device meets its edited recompute: writing the HB Model is refused.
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
    pv.set_text(quantity, "4")
    doc.NewSolution(False)
    errors = [str(e) for o in doc.Objects for e in o.RuntimeMessages(GH_RuntimeMessageLevel.Error)]
    assert any("Two different Exhaust Ventilators" in e for e in errors), errors
    assert path.read_bytes() == before
    print("PASS | Data Dam | stale device conflicts with its recompute, prior file intact")


if __name__ == "__main__":
    tb.run_fixture(replay)
