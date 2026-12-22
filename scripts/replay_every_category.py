# /// script
# requires-python = ">=3.9"
# ///
"""Rhino 8 ScriptEditor (Python 3) only. Replay all ten shared categories in one native GH1 definition.

Shared collections v2, phase 11 (PH-Tools/honeybee_ph#225). The worktree's user objects are placed into the
Thermal Bridges fixture, in the order a real definition has them:

    Add Thermal Bridges > Add Mech Systems > Add Exhaust (first HB Room only) > Apply SHW > Add Renewable
    > Add Foundations > Bldg Segment > Add Thermal Bridges (first HB Room only, GH #118) > HB Model > HB Move

Every component runs the worktree packages in a private IronPython engine (see replay_thermal_bridges.py), and
the HBJSON written on the canvas is then converted by the PHX worktree's own CPython, as the export components
do. Run it only in a disposable Rhino with one empty, unsaved document in metres and no Grasshopper
definitions open.
"""

import importlib.util
import json
import re
import subprocess
from pathlib import Path

import Grasshopper as gh
import Rhino
from Grasshopper.Kernel.Parameters import Param_Curve
from Grasshopper.Kernel.Special import GH_BooleanToggle, GH_Panel

_SPEC = importlib.util.spec_from_file_location(
    "replay_pv", str(Path(__file__).resolve().parent / "replay_renewables.py")
)
pv = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(pv)
tb = pv.tb

NAMES = {
    "ventilator": "HBPH - Ventilator",
    "ventilation": "HBPH - Create Ventilation System",
    "heater": "HBPH - Create Space Conditioning System",
    "cooling": "HBPH - Create Cooling Params",
    "drying": "HBPH - Create Cooling Params",
    "heat_pump": "HBPH - Create Space Conditioning System",
    "supportive": "HBPH - Create Supportive Device",
    "mech": "HBPH - Add Mech Systems",
    "exhaust": "HBPH - Create Exhaust Ventilator",
    "add_exhaust": "HBPH - Add Exhaust Ventilator",
    "tank": "HBPH - Create SHW Tank",
    "shw": "HBPH - Create SHW System",
    "apply_shw": "HBPH - Apply SHW System",
    "array": "HBPH - Create PV System",
    "add_array": "HBPH - Add Renewable Energy Devices",
    "foundation": "HBPH - Create Foundation",
    "add_foundation": "HBPH - Add Foundations",
    "late_tb": "HBPH - Create Thermal Bridges",
    "add_late_tb": "HBPH - Add Thermal Bridges to Rooms",
}
# -- By position: Create Space Conditioning System and Create Cooling Params rename their inputs while they run.
SYSTEM_TYPE, NAME, COVERAGE = 0, 1, 2
RECIRCULATION, DEHUMIDIFICATION = 8, 9
COOLING_TYPE, COOLING_CAPACITY = 0, 6

# -- 'pv.run_check' runs this in the private engine.
pv.CHECK = """
import honeybee_ph, honeybee_phhvac, os
for package in (honeybee_ph, honeybee_phhvac):
    assert os.path.realpath(package.__file__).startswith(os.path.realpath(root) + os.sep)
MANY = ("heating_systems", "heat_pump_systems", "supportive_devices", "renewable_devices")
MOVED = ("ventilation_system", "hot_water_system", "renewable_devices")  # -- These hold geometry
def items(hvac, key):
    held = getattr(hvac, key)
    return sorted(held) if key.endswith("s") else [held]
for x, start in ((m, 0), (b, 10), (loaded, 10)):
    first, rest = x.rooms[0], x.rooms[1:]
    for key in MANY + ("ventilation_system", "hot_water_system"):
        per = [items(r.properties.ph_hvac, key) for r in x.rooms]
        assert all(len(p) == 1 and p[0].is_read_only for p in per), (key, per)
        shared = all(p[0] is per[0][0] for p in per)
        assert shared or (x is b and key in MOVED and all(p[0].has_same_configuration(per[0][0]) for p in per)), key
    exhaust = [len(r.properties.ph_hvac.exhaust_vent_devices) for r in x.rooms]
    assert exhaust == [1, 0, 0, 0], exhaust  # -- Sparse links stay where they were put
    segment = first.properties.ph.ph_bldg_segment
    slab = first.properties.ph.ph_foundations[0]
    assert all(r.properties.ph.ph_bldg_segment is segment for r in x.rooms) and segment.is_read_only
    assert all(r.properties.ph.ph_foundations[0] is slab for r in x.rooms) and slab.is_read_only
    runs = [r.properties.ph.thermal_bridges for r in x.rooms]
    assert len(gathered) == 3 and late not in gathered
    assert [sorted(t) for t in runs] == [sorted(gathered + [late])] + [sorted(gathered)] * 3, runs
    assert runs[0][late].quantity == 3.0
    every = x.properties.ph.thermal_bridges
    assert len(every) == 4 and all(t.geometry.vertices[0].x == start for t in every.values())
    assert abs(sum(t.length * t.psi_value * t.quantity for t in every.values()) - (0.9 + 3 * 0.3)) < 1e-8
    assert first.properties.ph_hvac.hot_water_system.number_tap_points == 4
data = json.loads(open(path).read())
counts = dict((k, len(v)) for k, v in data["properties"]["ph_hvac"].items() if isinstance(v, list))
assert counts == dict.fromkeys(counts, 1) and len(counts) == 7, counts
ph = data["properties"]["ph"]
written = [len(ph[k]) for k in ("building_segments", "foundations", "thermal_bridges", "thermal_bridge_collections")]
assert written == [1, 1, 4, 2], written
"""


def convert(path, folder):
    """Convert the canvas's file with the PHX worktree's interpreter. Return the METr JSON and WUFI XML text."""
    phx = tb.ROOT / "PHX"
    python = str(phx / ".venv" / "bin" / "python")
    for script, flags in (("hbjson_to_metr_json.py", []), ("hbjson_to_wufi_xml.py", ["0"])):
        command = [python, str(phx / "PHX" / script), str(path), "out", folder, "True", "False", "False", "False"]
        done = subprocess.run(command + flags, capture_output=True, text=True, cwd=str(phx))
        if done.returncode or done.stderr:  # -- PHX.run stops the export component on either
            raise AssertionError(done.stderr or done.stdout)
        warnings = [line for line in done.stdout.splitlines() if "WARNING" in line]
        if any("No people found" not in w and "No infiltration found" not in w for w in warnings):
            raise AssertionError(warnings)  # -- The fixture has no loads, and nothing else to report
    return tuple((Path(folder) / name).read_text(encoding="utf-8") for name in ("out.json", "out.xml"))


def check_exports(metr_text, wufi_text, capacity):
    (variant,) = json.loads(metr_text)["lVariant"]
    (zone,), (system,) = variant["building"]["lZone"], variant["HVAC"]["lSystem"]
    names = sorted(d["n"] for d in system["lDevice"])
    assert names == ["Heat pump", "Heater", "Roof PV", "__unnamed_ventilator__", "_unnamed_hw_tank_"], names
    assert [d["renEnPV"] for d in system["lDevice"] if d["typeDev"] == 10] == [1000.0]
    assert [(d["n"], d["quantity"]) for d in system["suppDev"]["lSuppDev"]] == [("Pump", 2)]
    assert [d["n"] for d in zone["lExhVent"]] == ["Fan"]
    assert len(zone["lFoundPH"]) == 1
    assert system["distrib"]["mrcpC"] == capacity, system["distrib"]["mrcpC"]
    lengths = [t["lengthTbZ"] * t["psiTbZ"] for t in zone["lTbZ"]]
    assert abs(sum(lengths) - 1.8) < 1e-6, zone["lTbZ"]
    blocks = re.findall(r"<ThermalBridge .*?</ThermalBridge>", wufi_text, re.S)
    psi_l = [
        float(re.search(r"<Length>(.*?)<", t).group(1)) * float(re.search(r"<PsiValue>(.*?)<", t).group(1))
        for t in blocks
    ]
    assert abs(sum(psi_l) - 1.8) < 1e-6, blocks
    assert len(re.findall(r"<PhotovoltaicRenewableEnergy>1000.0<", wufi_text)) == 1
    cooling = re.findall(r"<MaxRecirculationAirCoolingPower.*?>(.*?)<", wufi_text)
    assert [float(kw) for kw in cooling] == [capacity], cooling


def replay(doc, folder):
    scripts = [o for o in doc.Objects if hasattr(o, "Code")]
    nodes = {o.Name: o for o in scripts}
    add_tb, segment = nodes["HBPH - Add Thermal Bridges to Rooms"], nodes["HBPH - Bldg Segment"]
    c = {key: pv.place(doc, name) for key, name in NAMES.items()}
    placed = list(c.values())

    def out(component):
        return list(component.Params.Output)[-1]

    def feed(target, nickname, source):
        pv.port(c[target].Params.Input, nickname).AddSource(source)

    def texts(key, **values):
        for nickname, text in values.items():
            pv.set_text(pv.port(c[key].Params.Input, nickname), text)

    def by_position(key, values):
        for i, text in values.items():
            pv.set_text(c[key].Params.Input[i], text)

    # -- The systems
    feed("ventilation", "vent_unit_", out(c["ventilator"]))
    by_position("heater", {SYSTEM_TYPE: "1-direct_electric", NAME: "Heater", COVERAGE: "0.4"})
    by_position("heat_pump", {SYSTEM_TYPE: "5-heat_pump_annual", NAME: "Heat pump", COVERAGE: "0.6"})
    by_position("cooling", {COOLING_TYPE: "2-Recirculating Air", COOLING_CAPACITY: "6 KW"})
    by_position("drying", {COOLING_TYPE: "3-Dehumidification"})
    c["heat_pump"].Params.Input[RECIRCULATION].AddSource(out(c["cooling"]))
    c["heat_pump"].Params.Input[DEHUMIDIFICATION].AddSource(out(c["drying"]))
    texts("supportive", _display_name="Pump", _device_type="6")
    texts("supportive", _device_quantity="2", _energy_demand_W="10", _yearly_runtime_kHrs="1.0")
    texts("exhaust", _name="Fan", _flow_rate_m3s="0.05", _annual_runtime_minutes="60", _type="3-User Defined")
    texts("exhaust", _quantity="1")
    feed("shw", "_tank_1_", out(c["tank"]))
    pv.port(c["shw"].Params.Input, "_num_tap_points_").PersistentData.Append(gh.Kernel.Types.GH_Integer(4))
    texts("array", _display_name="Roof PV", _array_size="6.5", _annual_kWh="1000")
    texts("foundation", _type="3")
    edge = Param_Curve()
    edge.CreateAttributes()
    points = [Rhino.Geometry.Point3d(x, 9, 0) for x in range(4)]
    edge.PersistentData.Append(gh.Kernel.Types.GH_Curve(Rhino.Geometry.PolylineCurve(points)))
    doc.AddObject(edge, False)
    first_create = next(o for o in scripts if o.Name == NAMES["late_tb"])
    c["late_tb"].Params.Input[0].AddSource(edge)
    c["late_tb"].Params.Input[2].AddSource(first_create.Params.Input[2].Sources[0])  # -- The same psi-value panel
    texts("late_tb", _quantities="3")

    # -- The HB Rooms, through every Add component
    feed("mech", "_hb_rooms", add_tb.Params.Output[1])
    feed("mech", "_ventilation_system", out(c["ventilation"]))
    feed("mech", "_space_conditioning_systems", out(c["heater"]))
    feed("mech", "_space_conditioning_systems", out(c["heat_pump"]))
    feed("mech", "_supportive_devices", out(c["supportive"]))
    first, rest = tb.partition(doc, out(c["mech"]), flatten=True)
    feed("add_exhaust", "_hb_rooms", first)
    feed("add_exhaust", "_exhaust_vent_devices", out(c["exhaust"]))
    feed("apply_shw", "_hb_rooms", out(c["add_exhaust"]))
    feed("apply_shw", "_hb_rooms", rest)
    feed("apply_shw", "_hb_shw", out(c["shw"]))
    feed("add_array", "_hb_rooms", out(c["apply_shw"]))
    feed("add_array", "_renewable_systems", out(c["array"]))
    feed("add_foundation", "_hb_rooms", out(c["add_array"]))
    feed("add_foundation", "_ph_foundations", out(c["foundation"]))
    segment_rooms = list(segment.Params.Input)[-1]
    segment_rooms.RemoveAllSources()
    segment_rooms.AddSource(out(c["add_foundation"]))
    (model_rooms,) = list(out(segment).Recipients)
    first, rest = tb.partition(doc, out(segment), flatten=True)
    c["add_late_tb"].Params.Input[0].AddSource(c["late_tb"].Params.Output[1])
    c["add_late_tb"].Params.Input[1].AddSource(first)
    model_rooms.RemoveAllSources()
    model_rooms.AddSource(c["add_late_tb"].Params.Output[1])
    model_rooms.AddSource(rest)

    directory = GH_Panel()
    directory.CreateAttributes()
    directory.UserText = folder
    doc.AddObject(directory, False)
    nodes["HB Dump Objects"].Params.Input[2].AddSource(directory)
    next(o for o in doc.Objects if isinstance(o, GH_BooleanToggle)).Value = True
    doc.Enabled = True
    doc.NewSolution(True)  # -- Every script compiles its saved code once. The installed v1 cannot run this graph.
    for old in Path(folder).glob("*.hbjson"):
        old.unlink()

    engine, _ = tb.isolated_engine()
    for component in scripts + placed:
        tb.bind(component, engine)

    def identifiers(param, scope):
        found = []
        for goo in param.VolatileData.AllData(True):
            scope.SetVariable("run", goo.Value)
            found.append(str(engine.Execute("str(run.identifier)", scope)))
        return found

    def solve_and_check(text, capacity, full):
        by_position("cooling", {COOLING_CAPACITY: text})
        tb.solve(doc, full=full)
        (path,) = Path(folder).glob("*.hbjson")
        scope = engine.CreateScope()
        scope.SetVariable("root", str(tb.ROOT))
        scope.SetVariable("path", str(path))
        tb.read_models(nodes, scope)
        scope.SetVariable("late", identifiers(c["late_tb"].Params.Output[1], scope)[0])
        scope.SetVariable("gathered_text", ",".join(identifiers(add_tb.Params.Input[0], scope)))
        engine.Execute("gathered = gathered_text.split(',')", scope)
        pv.run_check(engine, scope)
        exports = Path(folder) / "exports"
        check_exports(*convert(path, str(exports)), capacity)

    solve_and_check("6 KW", 6.0, full=True)
    print("PASS | ten categories on 4 HB Rooms | Model, Move, file, METr JSON and WUFI XML")
    solve_and_check("8 KW", 8.0, full=False)
    solve_and_check("6 KW", 6.0, full=False)
    print("PASS | an edited Cooling Params reaches the exports after a partial solve, and back")


if __name__ == "__main__":
    tb.run_fixture(replay)
