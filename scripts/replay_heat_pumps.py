# /// script
# requires-python = ">=3.9"
# ///
"""Rhino 8 ScriptEditor (Python 3) only. Replay shared Heat Pump Systems with cooling in the native GH1 fixture.

Shared collections v2, phase 10 (PH-Tools/honeybee_ph#223). Two of the worktree's Create Cooling Params
user objects feed two Create Space Conditioning Systems (an annual and a monthly heat pump), and Add Mech
Systems serves the HB Rooms with both and a heater, between Add Thermal Bridges and Bldg Segment of the
Thermal Bridges fixture. Every component then runs the worktree packages in a private IronPython engine
(see replay_thermal_bridges.py). Run it only in a disposable Rhino with one empty, unsaved document in
metres and no Grasshopper definitions open.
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

CREATE = "HBPH - Create Space Conditioning System"
COOLING = "HBPH - Create Cooling Params"
# -- Inputs by position: both components rename theirs for the chosen type while they run.
SYSTEM_TYPE, NAME, HEATING, COP, TEMPS, _, COOLED, _, RECIRCULATION, DEHUMIDIFICATION, _ = range(11)
COOLING_TYPE, COOLING_NAME, _, COOLING_COP, _, _, CAPACITY, _, VARIABLE = range(9)

# -- 'pv.run_check' runs this in the private engine.
pv.CHECK = """
from honeybee_ph_utils.read_only import ReadOnlyError
import honeybee_phhvac.heat_pumps, os
assert os.path.realpath(honeybee_phhvac.heat_pumps.__file__).startswith(os.path.realpath(root) + os.sep)
def held(x):
    return [dict((s.identifier, s) for s in r.properties.ph_hvac.heat_pump_systems) for r in x.rooms]
for x in (m, b, loaded):
    per = held(x)
    assert len(per) == 4 and all(sorted(p) == sorted([annual_id, monthly_id]) for p in per), per
    assert all(p[k] is per[0][k] for p in per for k in p), per  # -- No geometry, so HB Move keeps one object too
    annual, monthly = per[0][annual_id], per[0][monthly_id]
    assert annual.is_read_only and monthly.is_read_only
    assert (annual.annual_COP, annual.percent_coverage, annual.cooling_params.percent_coverage) == (3.2, 0.6, cooled)
    assert (monthly.COP_1, monthly.COP_2, monthly.percent_coverage) == (2.8, 2.8, 0.0), monthly.to_dict()
    assert monthly.cooling_params.percent_coverage == 0.25
    assert (monthly.ambient_temp_1, monthly.ambient_temp_2) == (0.0, 0.0), monthly.to_dict()
    for p in (annual, monthly):
        used = [n for n in ("ventilation", "recirculation", "dehumidification", "panel") if getattr(p.cooling_params, n).used]
        assert used == ["recirculation", "dehumidification"], used
        r = p.cooling_params.recirculation
        assert (r.annual_COP, r.capacity, r.flow_rate_variable, r.display_name) == (cop, 6.0, False, "Fan_coil"), r.to_dict()
    assert annual.cooling_params.recirculation is not monthly.cooling_params.recirculation
    for r in x.rooms:
        hvac = r.properties.ph_hvac
        assert hvac.host is r and [s.identifier for s in hvac.heating_systems] == [heater_id]
    assert len(x.properties.ph_hvac.heat_pump_systems) == 2
assert all(not r.properties.ph_hvac.heat_pump_systems for r in upstream)  # -- Add Thermal Bridges output unchanged
data = json.loads(open(path).read())
assert sorted(d["identifier"] for d in data["properties"]["ph_hvac"]["heat_pump_systems"]) == sorted([annual_id, monthly_id])
assert all(r["properties"]["ph_hvac"]["heat_pump_system_ids"] == sorted([annual_id, monthly_id]) for r in data["rooms"])
try:
    held(m)[0][annual_id].cooling_params.recirculation.capacity = 1.0
    raise AssertionError("Cooling Params edit was not refused")
except ReadOnlyError:
    pass
"""


def replay(doc, folder):
    scripts = [o for o in doc.Objects if hasattr(o, "Code")]
    nodes = {o.Name: o for o in scripts}
    names = (COOLING, COOLING, CREATE, CREATE, CREATE, "HBPH - Add Mech Systems")
    recirculation, dehumidification, annual, monthly, heater, mech = placed = [pv.place(doc, n) for n in names]

    def set_inputs(component, texts):
        for i, text in texts.items():
            pv.set_text(component.Params.Input[i], text)

    systems = pv.port(mech.Params.Input, "_space_conditioning_systems")
    for component in (annual, monthly, heater):
        systems.AddSource(list(component.Params.Output)[-1])
    for component in (annual, monthly):  # -- One Cooling Params component feeds both heat pumps
        component.Params.Input[RECIRCULATION].AddSource(list(recirculation.Params.Output)[-1])
        component.Params.Input[DEHUMIDIFICATION].AddSource(list(dehumidification.Params.Output)[-1])
    set_inputs(recirculation, {COOLING_TYPE: "2-Recirculating Air", COOLING_NAME: "Fan coil"})
    set_inputs(recirculation, {CAPACITY: "6 KW", VARIABLE: "False"})
    set_inputs(dehumidification, {COOLING_TYPE: "3-Dehumidification"})  # -- Its name is left blank
    set_inputs(annual, {SYSTEM_TYPE: "5-heat_pump_annual", NAME: "Annual", HEATING: "0.6", COP: "3.2"})
    set_inputs(monthly, {SYSTEM_TYPE: "6-heat_pump_monthly", NAME: "Monthly", HEATING: "0", COP: "2.8", TEMPS: "0"})
    set_inputs(monthly, {COOLED: "0.25"})
    set_inputs(heater, {SYSTEM_TYPE: "1-direct_electric", HEATING: "0.4"})

    add_tb = nodes["HBPH - Add Thermal Bridges to Rooms"]
    pv.port(mech.Params.Input, "_hb_rooms").AddSource(add_tb.Params.Output[1])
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
    pv.lenient_solve(doc, placed)  # -- Every script compiles its saved code once
    for old in Path(folder).glob("*.hbjson"):
        old.unlink()

    engine, scope = tb.isolated_engine()
    for component in scripts + placed:
        tb.bind(component, engine)

    def created(component):
        scope.SetVariable("created", list(component.Params.Output)[-1].VolatileData.get_Branch(0)[0].Value)
        return str(engine.Execute("created.identifier", scope))

    identifiers = []
    for i, (cop, cooled) in enumerate((("3.5", "0.75"), ("4", "0"), ("3.5", "0.75"))):
        set_inputs(recirculation, {COOLING_COP: cop})
        set_inputs(annual, {COOLED: cooled})
        tb.solve(doc, full=i == 0)  # -- First on the worktree packages everywhere, then partial solves
        (path,) = Path(folder).glob("*.hbjson")
        tb.read_models(nodes, scope)
        identifiers.append(tuple(created(c) for c in (annual, monthly, heater)))
        for key, identifier in zip(("annual_id", "monthly_id", "heater_id"), identifiers[-1]):
            scope.SetVariable(key, identifier)
        scope.SetVariable("cop", float(cop))
        scope.SetVariable("cooled", float(cooled))
        scope.SetVariable("path", str(path))
        upstream = tb.List[tb.System.Object]()  # -- A .NET list: a Python list would cross into IronPython as a proxy
        for goo in add_tb.Params.Output[1].VolatileData.AllData(True):
            upstream.Add(goo.Value)
        scope.SetVariable("upstream", upstream)
        pv.run_check(engine, scope)
        print("PASS | cooling COP {} covering {} | two shared heat pumps on 4 HB Rooms, file".format(cop, cooled))
    assert len(set(identifiers)) == 1 and len(set(identifiers[0])) == 3, identifiers
    print("PASS | Both heat pumps kept their identifiers across {} recomputes".format(len(identifiers)))

    # -- A held, stale heat pump meets its recompute with edited Cooling Params: writing the HB Model is refused.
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

    def solve_with_errors():
        doc.NewSolution(False)
        return [str(e) for o in doc.Objects for e in o.RuntimeMessages(GH_RuntimeMessageLevel.Error)]

    recirculation.ExpireSolution(False)  # -- Recomputed with the same inputs: no conflict with the held copy
    assert solve_with_errors() == []
    print("PASS | Data Dam | a held heat pump equals its unchanged recompute")
    (path,) = Path(folder).glob("*.hbjson")
    before = path.read_bytes()
    set_inputs(recirculation, {COOLING_COP: "5"})
    errors = solve_with_errors()
    assert any("Two different Heat Pump Systems" in e and "cooling_params" in e for e in errors), errors
    assert path.read_bytes() == before
    print("PASS | Data Dam | stale Cooling Params conflict with their recompute, prior file intact")


if __name__ == "__main__":
    tb.run_fixture(replay)
