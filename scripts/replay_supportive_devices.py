# /// script
# requires-python = ">=3.9"
# ///
"""Rhino 8 ScriptEditor (Python 3) only. Replay a shared Supportive Device in the native GH1 fixture.

Shared collections v2, phase 07 (PH-Tools/honeybee_ph#217). The worktree's Create Supportive Device,
Add Mech Supportive Devices and Add Mech Systems user objects are placed into the Thermal Bridges
fixture, between Add Thermal Bridges and Bldg Segment. Both 'Add' components receive the same device
(which must stay one device), then each one alone. Every component then runs the worktree packages in a private IronPython
engine (see replay_thermal_bridges.py). Run it only in a disposable Rhino with one empty, unsaved
document in metres and no Grasshopper definitions open.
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

PLACED = ("HBPH - Create Supportive Device", "HBPH - Add Mech Supportive Devices", "HBPH - Add Mech Systems")

# -- 'pv.run_check' runs this in the private engine.
pv.CHECK = """
from honeybee_ph_utils.read_only import ReadOnlyError
import honeybee_phhvac.supportive_device, os
assert os.path.realpath(honeybee_phhvac.supportive_device.__file__).startswith(os.path.realpath(root) + os.sep)
def held(x):
    return [sorted(r.properties.ph_hvac.supportive_devices) for r in x.rooms]
for x in (m, b, loaded):
    per = held(x)
    assert len(per) == 4 and all(len(p) == 1 for p in per), per
    assert all(p[0] is per[0][0] for p in per), per  # -- No geometry, so HB Move keeps one object too
    d = per[0][0]
    assert d.is_read_only and d.identifier == ident, (d.identifier, ident)
    assert (d.quantity, d.norm_energy_demand_W, d.annual_period_operation_khrs) == (2, watts, 1.0), d.to_dict()
    assert d.in_conditioned_space is True and d.device_type == 6 and d.ihg_usage_profile == 4, d.to_dict()
    assert all(r.properties.ph_hvac.host is r for r in x.rooms)
    assert len(x.properties.ph_hvac.supportive_devices) == 1
assert all(not r.properties.ph_hvac.supportive_devices for r in upstream)  # -- Add Thermal Bridges output unchanged
data = json.loads(open(path).read())
assert [d["identifier"] for d in data["properties"]["ph_hvac"]["supportive_devices"]] == [ident]
assert all(r["properties"]["ph_hvac"]["supportive_device_ids"] == [ident] for r in data["rooms"])
try:
    held(m)[0][0].quantity = 5
    raise AssertionError("Supportive Device edit was not refused")
except ReadOnlyError:
    pass
"""


def replay(doc, folder):
    scripts = [o for o in doc.Objects if hasattr(o, "Code")]
    nodes = {o.Name: o for o in scripts}
    create, add, mech = placed = [pv.place(doc, name) for name in PLACED]
    for nickname, text in (
        ("_display_name", "DHW pump"),
        ("_device_type", "6"),
        ("_device_quantity", "2"),
        ("_yearly_runtime_kHrs", "1.0"),
    ):
        pv.set_text(pv.port(create.Params.Input, nickname), text)
    watts = pv.port(create.Params.Input, "_energy_demand_W")

    add_tb = nodes["HBPH - Add Thermal Bridges to Rooms"]
    pv.port(add.Params.Input, "_hb_rooms").AddSource(add_tb.Params.Output[1])
    pv.port(mech.Params.Input, "_hb_rooms").AddSource(list(add.Params.Output)[-1])
    for component in (add, mech):
        pv.port(component.Params.Input, "_supportive_devices").AddSource(list(create.Params.Output)[-1])
    rooms = list(nodes["HBPH - Bldg Segment"].Params.Input)[-1]
    rooms.RemoveAllSources()
    rooms.AddSource(list(mech.Params.Output)[-1])

    directory = GH_Panel()
    directory.CreateAttributes()
    directory.UserText = folder
    doc.AddObject(directory, False)
    nodes["HB Dump Objects"].Params.Input[2].AddSource(directory)
    next(o for o in doc.Objects if isinstance(o, GH_BooleanToggle)).Value = True
    doc.Enabled = True
    pv.set_text(watts, "10")
    pv.lenient_solve(doc, placed)  # -- Every script compiles its saved code once
    for old in Path(folder).glob("*.hbjson"):
        old.unlink()

    engine, scope = tb.isolated_engine()
    for component in scripts + placed:
        tb.bind(component, engine)

    identifiers = []
    device = list(create.Params.Output)[-1]
    cases = (("10", 10.0, (add, mech)), ("50", 50.0, (add,)), ("10", 10.0, (mech,)))
    for i, (text, value, adders) in enumerate(cases):
        pv.set_text(watts, text)
        for component in (add, mech):
            devices = pv.port(component.Params.Input, "_supportive_devices")
            devices.RemoveAllSources()
            if component in adders:
                devices.AddSource(device)
            devices.ExpireSolution(False)
        tb.solve(doc, full=i == 0)  # -- First on the worktree packages everywhere, then partial solves
        (path,) = Path(folder).glob("*.hbjson")
        tb.read_models(nodes, scope)
        scope.SetVariable("created", list(create.Params.Output)[-1].VolatileData.get_Branch(0)[0].Value)
        identifiers.append(str(engine.Execute("created.identifier", scope)))
        scope.SetVariable("ident", identifiers[-1])
        scope.SetVariable("watts", value)
        scope.SetVariable("path", str(path))
        upstream = tb.List[tb.System.Object]()  # -- A .NET list: a Python list would cross into IronPython as a proxy
        for goo in add_tb.Params.Output[1].VolatileData.AllData(True):
            upstream.Add(goo.Value)
        scope.SetVariable("upstream", upstream)
        pv.run_check(engine, scope)
        print(
            "PASS | 2 x {} W | added by {} | one shared device on 4 HB Rooms, Model, Move, file".format(
                text, " and ".join(c.Name for c in adders)
            )
        )
    assert len(set(identifiers)) == 1, identifiers
    print("PASS | Create Supportive Device kept its identifier across 3 recomputes")

    # -- A held, stale device meets its edited recompute: writing the HB Model is refused.
    dam = gh.Instances.ComponentServer.EmitObject(tb.System.Guid("65283518-ad00-49d3-87fb-f76823ebb162"))
    dam.CreateAttributes()
    doc.AddObject(dam, False)
    first, rest = tb.partition(doc, list(mech.Params.Output)[-1], flatten=True)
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
    pv.set_text(watts, "50")
    doc.NewSolution(False)
    errors = [str(e) for o in doc.Objects for e in o.RuntimeMessages(GH_RuntimeMessageLevel.Error)]
    assert any("Two different Supportive Devices" in e for e in errors), errors
    assert path.read_bytes() == before
    print("PASS | Data Dam | stale device conflicts with its recompute, prior file intact")


if __name__ == "__main__":
    tb.run_fixture(replay)
