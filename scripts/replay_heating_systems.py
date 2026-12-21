# /// script
# requires-python = ">=3.9"
# ///
"""Rhino 8 ScriptEditor (Python 3) only. Replay shared Heating Systems in the native GH1 fixture.

Shared collections v2, phase 09 (PH-Tools/honeybee_ph#221). Three of the worktree's Create Space
Conditioning System user objects (a main heater, an oil boiler and a heat pump) feed one Add Mech
Systems, with no Ventilation System, between Add Thermal Bridges and Bldg Segment of the Thermal
Bridges fixture. Every component then runs the worktree packages in a private IronPython engine (see
replay_thermal_bridges.py). Run it only in a disposable Rhino with one empty, unsaved document in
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
# -- Create's inputs by position: it renames them for the chosen type while it runs.
SYSTEM_TYPE, NAME, COVERAGE, FUEL = range(4)

# -- 'pv.run_check' runs this in the private engine.
pv.CHECK = """
from honeybee_ph_utils.read_only import ReadOnlyError
import honeybee_phhvac.heating, os
assert os.path.realpath(honeybee_phhvac.heating.__file__).startswith(os.path.realpath(root) + os.sep)
def held(x):
    return [dict((s.identifier, s) for s in r.properties.ph_hvac.heating_systems) for r in x.rooms]
for x in (m, b, loaded):
    per = held(x)
    assert len(per) == 4 and all(sorted(p) == sorted([main_id, boiler_id]) for p in per), per
    assert all(p[k] is per[0][k] for p in per for k in p), per  # -- No geometry, so HB Move keeps one object too
    main, boiler = per[0][main_id], per[0][boiler_id]
    assert main.is_read_only and boiler.is_read_only
    assert (type(main).__name__, main.display_name, main.percent_coverage) == (class_name, "Main", coverage), main.to_dict()
    assert (type(boiler).__name__, boiler.fuel, boiler.percent_coverage) == ("PhHeatingFossilBoiler", "OIL", 0.25)
    assert boiler.display_name == "__unnamed_system__", boiler.display_name
    for r in x.rooms:
        hvac = r.properties.ph_hvac
        assert hvac.host is r and hvac.ventilation_system is None
        assert [(p.identifier, p.percent_coverage) for p in hvac.heat_pump_systems] == [(pump_id, 0.15)]
    assert len(x.properties.ph_hvac.heating_systems) == 2
assert all(not r.properties.ph_hvac.heating_systems for r in upstream)  # -- Add Thermal Bridges output unchanged
data = json.loads(open(path).read())
assert sorted(d["identifier"] for d in data["properties"]["ph_hvac"]["heating_systems"]) == sorted([main_id, boiler_id])
assert all(r["properties"]["ph_hvac"]["heating_system_ids"] == sorted([main_id, boiler_id]) for r in data["rooms"])
try:
    held(m)[0][main_id].percent_coverage = 1.0
    raise AssertionError("Heating System edit was not refused")
except ReadOnlyError:
    pass
"""


def replay(doc, folder):
    scripts = [o for o in doc.Objects if hasattr(o, "Code")]
    nodes = {o.Name: o for o in scripts}
    main, boiler, pump, mech = placed = [pv.place(doc, n) for n in (CREATE, CREATE, CREATE, "HBPH - Add Mech Systems")]
    systems = pv.port(mech.Params.Input, "_space_conditioning_systems")
    for component in (main, boiler, pump):
        systems.AddSource(list(component.Params.Output)[-1])

    def set_inputs(component, *texts):
        for i, text in enumerate(texts):
            if text is not None:
                pv.set_text(component.Params.Input[i], text)

    set_inputs(boiler, "2-fossil_boiler", None, "0.25", "2-Oil")  # -- Its name is left blank
    set_inputs(pump, "5-heat_pump_annual", "Heat pump", "0.15")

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
    set_inputs(main, "1-direct_electric", "Main", "0.6")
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
    cases = (
        ("1-direct_electric", "0.6", 0.6, "PhHeatingDirectElectric"),
        ("3-wood_boiler", "0.5", 0.5, "PhHeatingWoodBoiler"),
        ("4-district_heat", "0", 0.0, "PhHeatingDistrict"),
        ("1-direct_electric", "0.6", 0.6, "PhHeatingDirectElectric"),
    )
    for i, (type_text, text, value, class_name) in enumerate(cases):
        set_inputs(main, type_text, None, text)
        tb.solve(doc, full=i == 0)  # -- First on the worktree packages everywhere, then partial solves
        (path,) = Path(folder).glob("*.hbjson")
        tb.read_models(nodes, scope)
        identifiers.append(tuple(created(c) for c in (main, boiler, pump)))
        for key, identifier in zip(("main_id", "boiler_id", "pump_id"), identifiers[-1]):
            scope.SetVariable(key, identifier)
        scope.SetVariable("class_name", class_name)
        scope.SetVariable("coverage", value)
        scope.SetVariable("path", str(path))
        upstream = tb.List[tb.System.Object]()  # -- A .NET list: a Python list would cross into IronPython as a proxy
        for goo in add_tb.Params.Output[1].VolatileData.AllData(True):
            upstream.Add(goo.Value)
        scope.SetVariable("upstream", upstream)
        pv.run_check(engine, scope)
        print("PASS | {} at {} | two shared heaters and a heat pump on 4 HB Rooms, file".format(type_text, text))
    assert len(set(identifiers)) == 1 and len(set(identifiers[0])) == 3, identifiers
    print("PASS | Create Space Conditioning System kept its identifiers across {} recomputes".format(len(cases)))

    # -- A held, stale heater meets its edited recompute: writing the HB Model is refused.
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
    set_inputs(main, None, None, "0.4")
    doc.NewSolution(False)
    errors = [str(e) for o in doc.Objects for e in o.RuntimeMessages(GH_RuntimeMessageLevel.Error)]
    assert any("Two different Heating Systems" in e for e in errors), errors
    assert path.read_bytes() == before
    print("PASS | Data Dam | stale heater conflicts with its recompute, prior file intact")


if __name__ == "__main__":
    tb.run_fixture(replay)
