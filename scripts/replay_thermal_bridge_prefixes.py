# /// script
# requires-python = ">=3.9"
# ///
"""Rhino 8 ScriptEditor, Python 3. Run only in a disposable, empty Rhino process.

Native HB Move prefix matrix for shared collections v2, phase 01 (PH-Tools/honeybee_ph#202).
v2 has no transform cache: moved HB Rooms hold equal collections, not one shared object.
"""

import json
from pathlib import Path
from runpy import run_path

import GH_IO
import Grasshopper as gh
import System
from Grasshopper.Kernel import GH_DocumentIO, GH_RuntimeMessageLevel
from Grasshopper.Kernel.Special import GH_BooleanToggle, GH_Panel

# ScriptEditor does not necessarily put the directory of this script on sys.path.
base = run_path(str(Path(__file__).with_name("replay_thermal_bridges.py")))


def second_move(move):
    """Read a second native component with fresh port IDs and the exact saved script."""
    spare = GH_DocumentIO()
    if not spare.Open(str(base["FIXTURE"])):
        raise RuntimeError("Cannot read the sample HB Move.")
    try:
        spare.Document.MutateAllIds()
        template = next(o for o in spare.Document.Objects if o.Name == "HB Move")
        template.IsolateObject()
        chunk = GH_IO.Serialization.GH_LooseChunk("Move")
        other = gh.Instances.ComponentServer.EmitObject(move.ComponentGuid)
        other.CreateAttributes()
        if not template.Write(chunk) or not other.Read(chunk):
            raise RuntimeError("Cannot duplicate HB Move.")
    finally:
        spare.Document.Dispose()
    assert other.Code == move.Code and other.InstanceGuid != move.InstanceGuid
    return other


# Pass only GH component handles into the private interpreter. Read the live HB
# outputs and compare them in IronPython, without marshalling them through CPython.
SETUP = """
import json, os, honeybee_ph, honeybee_ph_rhino
from honeybee_energy_ph.construction.thermal_bridge import PhThermalBridge
from honeybee.model import Model
for package in (honeybee_ph, honeybee_ph_rhino):
    assert os.path.realpath(package.__file__).startswith(os.path.realpath(root) + os.sep)
moves = []
original_move = PhThermalBridge.move
def count_move(run, *args):
    moves.append(str(run.identifier))
    return original_move(run, *args)
PhThermalBridge.move = count_move

def items(node):
    port = list(node.Params.Output)[-1]
    return [goo.Value for goo in port.VolatileData.AllData(True) if goo is not None]
def runs(x):
    return x.properties.ph.thermal_bridges
def sig(x):
    return sorted((t.identifier,t.geometry.vertices[0].x,t.length,t.psi_value,t.quantity,
                   t.fRsi_value,t.group_type.number) for t in runs(x).values())
def membership(m):
    return sorted((r.identifier,runs(r).identifier,sorted(runs(r))) for r in m.rooms)
def check(m, n, starts):
    assert len(m.rooms)==len(set(r.identifier for r in m.rooms))==n
    assert len(runs(m))==len(starts)*3
    rows=sig(m)
    assert sorted(row[1] for row in rows)==sorted(starts*3), rows
    assert abs(sum(row[2]*row[3]*row[4] for row in rows)-0.9*len(starts)) < 1e-8
def reloaded(expected, n, starts):
    observed, = items(load)
    for obj in (expected, observed):
        check(obj, n, starts)
    assert sig(expected)==sig(observed)
    assert membership(expected)==membership(observed)
def moved_ids(rooms):
    assert all(runs(r).identifier==runs(rooms[0]).identifier for r in rooms)
    return set(runs(rooms[0]))
def inspect_case(label, n, starts):
    site, = items(model)
    p, q = items(move), items(other)
    if label in ("control","nested","repeat","distinct"):
        first, = p
        second, = q
        check(site,4,[0])
        check(first,4,[10])
        reloaded(second,n,starts)
        src, a, b = [moved_ids(obj.rooms) for obj in (site,first,second)]
        if label=="control":
            assert src==a==b and len(moves)==24  # -- 2 moves x 4 HB Rooms x 3 runs
        else:
            assert src.isdisjoint(a|b)
            assert (a==b if label=="repeat" else a.isdisjoint(b))
            assert set(runs(first.rooms[0]))==set(runs(original.rooms[0]).prefixed("B"))
            if label=="nested":
                assert set(runs(second.rooms[0]))==set(runs(first.rooms[0]).prefixed("B"))
                assert all(r.identifier.startswith("B_B_") for r in second.rooms)
            assert (membership(first)==membership(second)) == (label=="repeat")
    else:
        reloaded(site,n,starts)
        if label.startswith("before"):
            # Unassigned Rooms start with independent empty collections.
            assert len(p)==3 and all(not runs(r) and runs(r).identifier is None for r in p)
            assert len(q)==1 and len(moved_ids(q))==3
            # -- Bldg Segment gives every gathered HB Room the whole union, live and after reload.
            observed, = items(load)
            for rooms in (items(segment), site.rooms, observed.rooms):
                assert all(len(runs(r))==len(starts)*3 for r in rooms), [len(runs(r)) for r in rooms]
        else:
            a,b = moved_ids(p),moved_ids(q)
            src = moved_ids(items(segment))
            assert len(src)==3 and src.isdisjoint(a|b)
            assert (a==b if label in ("split-B","replace-B") else a.isdisjoint(b))
            if label in ("split-B","replace-B"):
                assert runs(p[0]).identifier==runs(q[0]).identifier
            if label=="subset-nested":
                assert len(p)==len(q)==1 and q[0].identifier=="B_"+p[0].identifier
    check(original,4,[0])
    assert sig(original)==original_sig
"""


def replay_prefixes(doc, folder):
    """Change only wiring and panels in a detached copy of the guarded sample."""
    solve, partition = base["solve"], base["partition"]
    scripts = [o for o in doc.Objects if hasattr(o, "Code")]
    nodes = {o.Name: o for o in scripts}
    assert len(scripts) == 10
    move = nodes["HB Move"]
    model = nodes["HB Model"]
    dump = nodes["HB Dump Objects"]
    load = nodes["HB Load Objects"]
    segment = nodes["HBPH - Bldg Segment"]
    source = segment.Params.Output[1]
    add = nodes["HBPH - Add Thermal Bridges to Rooms"]
    raw = nodes["HB Room from Solid"].Params.Output[1]

    def panel(text):
        obj = GH_Panel()
        obj.CreateAttributes()
        obj.UserText = text
        doc.AddObject(obj, False)
        return obj

    def wire(port, *sources):
        port.RemoveAllSources()
        for s in sources:
            port.AddSource(s)
        port.ExpireSolution(False)

    other = second_move(move)
    doc.AddObject(other, False)
    scripts.append(other)
    out, out2 = move.Params.Output[0], other.Params.Output[0]
    wire(other.Params.Input[1], move.Params.Input[1].Sources[0])
    wire(other.Params.Input[0], out)
    wire(dump.Params.Input[0], out2)
    wire(dump.Params.Input[2], panel(folder))
    next(o for o in doc.Objects if isinstance(o, GH_BooleanToggle)).Value = True
    doc.Enabled = True

    # Initialize each saved script with the installed runtime before private binding.
    solve(doc)
    (path,) = Path(folder).glob("*.hbjson")
    installed = json.loads(path.read_text(encoding="utf-8"))
    assert len(installed["rooms"]) == 4
    assert len(installed["properties"]["ph"]["bldg_segments"][0]["thermal_bridges"]) == 3
    engine, scope = base["isolated_engine"]()
    for obj in scripts:
        base["bind"](obj, engine)
    for name, component in (("model", model), ("move", move), ("other", other), ("load", load), ("segment", segment)):
        scope.SetVariable(name, component)
    engine.Execute(SETUP, scope)

    def capture(label, count, starts):
        path.unlink()
        engine.Execute("del moves[:]", scope)
        solve(doc, full=label == "control")
        if label == "control":
            engine.Execute("original, = items(model); original_sig = sig(original)", scope)
        engine.Execute("inspect_case({!r}, {}, {})".format(label, count, starts), scope)
        assert path.is_file()
        print("PASS | {} | {} Rooms | {} runs | X {} m".format(label, count, 3 * len(starts), starts))

    capture("control", 4, [20])
    prefix = panel("B")
    wire(move.Params.Input[2], panel("B"))
    wire(other.Params.Input[2], prefix)
    capture("nested", 4, [20])
    wire(other.Params.Input[0], model.Params.Output[1])
    capture("repeat", 4, [10])
    prefix.UserText = "C"
    prefix.ExpireSolution(False)
    capture("distinct", 4, [10])

    # Move just one gathered Room. Reassemble the site through the original HB Model.
    first, rest = partition(doc, source, True)
    wire(move.Params.Input[0], first)
    wire(other.Params.Input[0], out)
    rooms = model.Params.Input[0]
    rooms.DataMapping = System.Enum.Parse(rooms.DataMapping.GetType(), "Flatten")
    wire(rooms, source, out, out2)
    wire(dump.Params.Input[0], model.Params.Output[1])
    prefix.UserText = "B"
    prefix.ExpireSolution(False)
    capture("subset-nested", 6, [0, 10, 20])
    wire(rooms, source, out)
    capture("subset", 5, [0, 10])
    wire(rooms, rest, out)
    capture("replace-one", 4, [0, 10])
    wire(other.Params.Input[0], rest)
    wire(rooms, source, out, out2)
    capture("split-B", 8, [0, 10])
    wire(rooms, out, out2)
    capture("replace-B", 4, [10])
    wire(rooms, source, out, out2)
    prefix.UserText = "C"
    prefix.ExpireSolution(False)
    capture("split-BC", 8, [0, 10, 10])

    # Repeat upstream of the gather, with only one Room passing through Add.
    one, unassigned = partition(doc, raw, True)
    wire(rooms, source)
    wire(move.Params.Input[0], unassigned)
    wire(add.Params.Input[1], one)
    wire(other.Params.Input[0], add.Params.Output[1])
    incoming = list(segment.Params.Input)[-1]
    incoming.DataMapping = System.Enum.Parse(incoming.DataMapping.GetType(), "Flatten")
    wire(incoming, add.Params.Output[1], unassigned, out)
    capture("before-empty", 7, [0])
    wire(incoming, add.Params.Output[1], unassigned, out2)
    capture("before-assigned", 5, [0, 10])

    # Two identical copies of the very same Room cannot coexist in one Model.
    wire(incoming, add.Params.Output[1], unassigned)
    wire(move.Params.Input[0], first)
    wire(other.Params.Input[0], first)
    prefix.UserText = "B"
    prefix.ExpireSolution(False)
    wire(rooms, source, out, out2)
    path.unlink()
    doc.NewSolution(False)
    # -- v2 Honeybee-PH no longer refuses this when writing; PHX refuses repeated certified HB Room IDs.
    errors = [(o.NickName, str(e)) for o in doc.Objects for e in o.RuntimeMessages(GH_RuntimeMessageLevel.Error)]
    print(
        "REPORT | two copies of one HB Room | file {} | errors {}".format(
            "written" if list(Path(folder).glob("*.hbjson")) else "not written", errors
        )
    )


if __name__ == "__main__":
    base["run_fixture"](replay_prefixes)
