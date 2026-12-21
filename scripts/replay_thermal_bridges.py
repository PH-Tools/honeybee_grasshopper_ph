# /// script
# requires-python = ">=3.9"
# ///
"""Rhino 8 ScriptEditor (Python 3) only. Replay the fixed GH1 fixture off canvas.

Shared collections v2, phases 01 and 02 (PH-Tools/honeybee_ph#202, #204). The saved components run the
worktree Honeybee-PH and honeybee_ph_rhino in a private IronPython engine, never Rhino's
shared interpreter. Run it only in a disposable Rhino with one empty, unsaved document in
metres. Expectations are the v2 ones: Create keeps run IDs across recomputes, a transform
gives each HB Room its own collection with the same IDs, and a held stale edit conflicts.
"""

import hashlib
import json
import tempfile
from pathlib import Path

import clr
import Grasshopper as gh
import Rhino
import System
from Grasshopper.Kernel import GH_DocumentIO, GH_RuntimeMessageLevel
from Grasshopper.Kernel.Special import GH_BooleanToggle, GH_Panel
from System.Collections.Generic import List
from System.Reflection import BindingFlags

clr.AddReference("IronPython")
from IronPython.Hosting import Python  # noqa: E402
from Microsoft.Scripting import SourceCodeKind  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "honeybee_grasshopper_ph" / "examples" / "Thermal Bridges - Native.gh"
DIGEST = "995210b93a7fca7c5de294183e188b9b7d8a7303d5ef8b6939a02e5ccf719d63"
FLAGS = BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.Instance


def isolated_engine():
    """Keep Rhino's shared interpreter and its loaded packages intact."""
    engine = Python.CreateEngine()
    paths = List[System.String]()
    for package in ("honeybee_ph", "honeybee_grasshopper_ph"):
        paths.Add(str(ROOT / package))
    for folder in Rhino.Runtime.PythonScript.Create().EvaluateExpression("__import__('sys').path"):
        paths.Add(folder)
    engine.SetSearchPaths(paths)
    for asm in System.AppDomain.CurrentDomain.GetAssemblies():
        name = asm.GetName().Name
        if name.startswith(
            ("Rhino", "System.Windows.Forms", "System.Drawing", "System.Xml", "Eto", "Microsoft.VisualBasic")
        ) or name in ("Grasshopper", "GhPython", "GH_IO", "System", "System.Core"):
            engine.Runtime.LoadAssembly(asm)
    scope = engine.CreateScope()
    scope.SetVariable("root", str(ROOT))
    engine.Execute("import Rhino, scriptcontext as sc; sc.doc = Rhino.RhinoDoc.ActiveDoc", scope)
    return engine, scope


def bind(component, engine):
    """Recompile the exact saved script in a private scope on this detached instance.

    GH1 has no public per-component search path. These private fields are version
    dependent. A failure here means the test harness needs updating.
    """
    base = component.GetType().BaseType
    assert base.GetField("m_previousRunCode", FLAGS).GetValue(component) == component.Code
    py = base.GetField("m_py", FLAGS).GetValue(component)
    field = py.GetType().BaseType.GetField("m_scope", FLAGS)
    old = field.GetValue(py)
    scope = engine.CreateScope()
    engine.Execute("import __builtin__; __builtins__ = __builtin__", scope)
    for key in ("exit", "ghdoc", "ghenv", "__name__"):
        scope.SetVariable(key, old.GetVariable(key))
    compiled = base.GetField("m_compiled_py", FLAGS).GetValue(component)
    code = engine.CreateScriptSourceFromString(component.Code, SourceCodeKind.File).Compile()
    compiled.GetType().GetField("m_code", FLAGS).SetValue(compiled, code)
    field.SetValue(py, scope)
    return scope


def solve(doc, full=True):
    doc.NewSolution(full)
    for obj in doc.Objects:
        for level in (GH_RuntimeMessageLevel.Warning, GH_RuntimeMessageLevel.Error):
            messages = list(obj.RuntimeMessages(level))
            if messages:
                raise RuntimeError("{}: {}".format(obj.NickName, messages))


def output(component):
    return list(component.Params.Output)[-1].VolatileData.get_Branch(0)[0].Value


def partition(doc, source, flatten=False):
    """Use native List Item and Cull Index to split the first HB Room from the rest."""

    def add(uid):
        obj = gh.Instances.ComponentServer.EmitObject(System.Guid(uid))
        obj.CreateAttributes()
        doc.AddObject(obj, False)
        port = obj.Params.Input[0]
        if flatten:
            port.DataMapping = System.Enum.Parse(port.DataMapping.GetType(), "Flatten")
        port.AddSource(source)
        return obj

    first = add("59daf374-bc21-4a5e-8282-5504fb7ae9ae")
    rest = add("501aecbb-c191-4d13-83d6-7ee32445ac50")
    rest.Params.Input[1].PersistentData.Append(gh.Kernel.Types.GH_Integer(0))
    return first.Params.Output[0], rest.Params.Output[0]


def split(doc, nodes):
    first, rest = partition(doc, nodes["HB Room from Solid"].Params.Output[1])
    target = nodes["HBPH - Add Thermal Bridges to Rooms"].Params.Input[1]
    target.RemoveAllSources()
    target.AddSource(first)
    list(nodes["HBPH - Bldg Segment"].Params.Input)[-1].AddSource(rest)


CHECK = """
import json, os, honeybee_ph, honeybee_ph_rhino
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import SegmentThermalBridgesRemovedError
for package in (honeybee_ph, honeybee_ph_rhino):
    assert os.path.realpath(package.__file__).startswith(os.path.realpath(root) + os.sep)
def runs(x):
    return x.properties.ph.thermal_bridges
def signature(x):
    return sorted((str(t.identifier),t.length,t.psi_value,t.quantity,t.fRsi_value,
                   t.group_type.number,t.geometry.vertices[0].x) for t in runs(x).values())
def verify(x,n,expected=0.9):
    assert len(x.rooms)==4 and len(set(r.identifier for r in x.rooms))==4
    # -- Moved HB Rooms each hold their own transformed collection with the same identifier.
    assert all(runs(r).identifier==runs(x.rooms[0]).identifier for r in x.rooms)
    assert len(runs(x))==3
    assert all(t.geometry.vertices[0].x==n and t.length==3 for t in runs(x).values())
    assert abs(sum(t.psi_value*t.quantity*t.length for t in runs(x).values())-expected)<1e-8
def shared(x):
    return all(runs(r) is runs(x.rooms[0]) for r in x.rooms)
assert set(runs(m))==set(runs(b))
assert len(moves)==12 and set(moves)==set(runs(b)), moves
verify(m,0)
verify(b,10)
verify(loaded,10)
assert shared(m) and shared(loaded)
assert signature(loaded)==signature(b)
assert runs(m.rooms[0]) is not runs(b.rooms[0])
obj=Model.from_dict(json.loads(json.dumps(b.to_dict())))
verify(obj,10)
assert shared(obj) and signature(obj)==signature(b)
assert b.to_dict()["properties"]["ph"]["registry_version"]==2
assert all(signature(Room.from_dict(json.loads(json.dumps(r.to_dict(False)))))==signature(b) for r in b.rooms)
try:
    b.rooms[0].properties.ph.ph_bldg_segment.thermal_bridges
    raise AssertionError('segment Thermal Bridges did not raise')
except SegmentThermalBridgesRemovedError:
    pass
# -- Phase 02: one read-only Building Segment, shared through HB Model, HB Move and HB Load Objects.
from honeybee_ph_utils.read_only import ReadOnlyError
seg = m.rooms[0].properties.ph.ph_bldg_segment
assert seg.is_read_only and all(r.properties.ph.ph_bldg_segment is seg for r in m.rooms + b.rooms)
seg_loaded = loaded.rooms[0].properties.ph.ph_bldg_segment
assert seg_loaded.is_read_only and seg_loaded.identifier == seg.identifier
assert all(r.properties.ph.ph_bldg_segment is seg_loaded for r in loaded.rooms)
assert seg_loaded.has_same_configuration(seg)
try:
    seg.site.climate.display_name = 'edited in place'
    raise AssertionError('segment edit was not refused')
except ReadOnlyError:
    pass
"""


def partial_solves(doc, nodes, engine, scope, path, count):
    """Expire only the edited input. Keep the preceding outputs alive as another branch would."""
    create = next(o for o in doc.Objects if o.Name == "HBPH - Create Thermal Bridges")
    psi = create.Params.Input[2].Sources[0]
    segment = nodes["HBPH - Bldg Segment"]
    name = segment.Params.Input[0].Sources[0]
    vector = nodes["HB Move"].Params.Input[1].Sources[0]
    engine.Execute("original = m; early = b; initial = runs(m.rooms[0])", scope)

    def update(source, x, heat_loss):
        engine.Execute("del moves[:]", scope)
        source.ExpireSolution(False)
        solve(doc, full=False)
        read_models(nodes, scope)
        scope.SetVariable("x", float(x))
        scope.SetVariable("heat_loss", heat_loss)
        engine.Execute(
            """
verify(original,0)
verify(early,10)
verify(m,0,heat_loss)
verify(b,x,heat_loss)
verify(loaded,x,heat_loss)
assert signature(b)==signature(loaded)
assert set(runs(m))==set(runs(b))
assert set(moves).issubset(runs(b))
""",
            scope,
        )

    def move_to(x):
        vector.PersistentData.Clear()
        vector.PersistentData.Append(gh.Kernel.Types.GH_Vector(Rhino.Geometry.Vector3d(x, 0, 0)))
        update(vector, x, 0.9)

    def edit(value):
        psi.UserText = value
        update(psi, 10, 1.2 if value == "0.20" else 0.9)
        # -- v2: Create keeps every run ID across a recompute, edited or not.
        engine.Execute("assert set(initial)==set(runs(m))", scope)

    name.UserText = "Revised " + str(count)
    update(name, 10, 0.9)
    # -- v2 has no transform cache, so the HB Move downstream of the renamed segment moves the runs again.
    engine.Execute("assert m is not original; assert runs(m.rooms[0]) is initial; renamed=m", scope)
    move_to(20)
    engine.Execute("assert m is renamed and len(moves)==12 and set(moves)==set(initial)", scope)
    move_to(10)
    edit("0.20")
    edit("0.10")
    print("PASS | partial solves | {} input Rooms | segment, vector, psi and return to initial values".format(count))
    if count != 4:
        return

    # Capture the first Room AFTER Add and pass the other three through live.
    # Hold the first revision, then change one upstream psi-value.
    source = nodes["HBPH - Add Thermal Bridges to Rooms"].Params.Output[1]
    first, rest = partition(doc, source, flatten=True)
    dam = gh.Instances.ComponentServer.EmitObject(System.Guid("65283518-ad00-49d3-87fb-f76823ebb162"))
    dam.CreateAttributes()
    doc.AddObject(dam, False)
    dam.Params.Input[0].AddSource(first)
    target = list(segment.Params.Input)[-1]
    target.RemoveAllSources()
    target.AddSource(dam.Params.Output[0])
    target.AddSource(rest)
    mode = dam.GetType().GetProperty("Mode", FLAGS)
    mode.SetValue(dam, System.Enum.Parse(mode.PropertyType, "Always"))
    solve(doc)
    before = path.read_bytes()
    mode.SetValue(dam, System.Enum.Parse(mode.PropertyType, "Never"))
    # v2: an unchanged recompute matches the held run; an edit under the same ID conflicts.
    psi.UserText = "0.10"
    psi.ExpireSolution(False)
    doc.NewSolution(False)
    assert not list(segment.RuntimeMessages(GH_RuntimeMessageLevel.Error))
    assert segment.Params.Output[1].VolatileDataCount == 4
    before = path.read_bytes()
    psi.UserText = "0.20"
    psi.ExpireSolution(False)
    doc.NewSolution(False)
    errors = list(segment.RuntimeMessages(GH_RuntimeMessageLevel.Error))
    assert any("share the identifier" in str(error) for error in errors), errors
    assert segment.Params.Output[1].VolatileDataCount == 0
    assert path.read_bytes() == before
    mode.SetValue(dam, System.Enum.Parse(mode.PropertyType, "Always"))
    update(dam, 10, 1.2)
    assert path.read_bytes() != before
    print("PASS | Data Dam | unchanged recompute accepted, stale edit blocked, prior file intact, released 1.20 W/K")

    tree_solves(doc, nodes, engine, scope, path, dam, mode)


def tree_solves(doc, nodes, engine, scope, path, dam, mode):
    """Reuse the flattened partition and Data Dam from the partial-solve test."""
    create = next(o for o in doc.Objects if o.Name == "HBPH - Create Thermal Bridges")
    edges = create.Params.Input[0].Sources[0]
    create.Params.Input[2].Sources[0].UserText = "0.10"
    add = nodes["HBPH - Add Thermal Bridges to Rooms"]
    tb, rooms = add.Params.Input[0], add.Params.Input[1]
    segment = nodes["HBPH - Bldg Segment"]
    tb.RemoveAllSources()
    tb.AddSource(create.Params.Output[1])
    enum = rooms.DataMapping.GetType()

    def edges_at(indices):
        edges.PersistentData.Clear()
        for y, index in enumerate(indices):
            points = [Rhino.Geometry.Point3d(x, y, 0) for x in range(4)]
            curve = gh.Kernel.Types.GH_Curve(Rhino.Geometry.PolylineCurve(points))
            edges.PersistentData.Append(curve, gh.Kernel.Data.GH_Path(index))
        edges.ExpireSolution(False)

    def verify_tree(n):
        read_models(nodes, scope)
        scope.SetVariable("n", n)
        engine.Execute(
            """
for obj, start in ((m,0),(b,10),(loaded,10)):
    assert len(obj.rooms)==4 and len(set(r.identifier for r in obj.rooms))==4, [r.identifier for r in obj.rooms]
    assert all(runs(r).identifier==runs(obj.rooms[0]).identifier for r in obj.rooms), [len(runs(r)) for r in obj.rooms]
    origins = sorted((t.geometry.vertices[0].x,t.geometry.vertices[0].y) for t in runs(obj).values())
    assert origins==[(start,y) for y in range(n)], origins
    assert abs(sum(t.length*t.psi_value*t.quantity for t in runs(obj).values())-n*0.30)<1e-8
assert signature(b)==signature(loaded)
""",
            scope,
        )

    def case(indices, geometry="None", bridges="None", members="Graft", simplify=False, reject=False):
        for port, mapping in ((create.Params.Input[0], geometry), (tb, bridges), (rooms, members)):
            port.DataMapping = System.Enum.Parse(enum, mapping)
        tb.Simplify = rooms.Simplify = simplify
        edges_at(indices)
        if reject:
            # -- Phase 02: Bldg Segment refuses an HB Room given twice, and nothing downstream is written.
            before = path.read_bytes()
            doc.NewSolution(True)
            errors = [str(e) for e in segment.RuntimeMessages(GH_RuntimeMessageLevel.Error)]
            assert any("input more than once" in e for e in errors), errors
            assert path.read_bytes() == before
            print("PASS | {} | repeated HB Rooms refused by Bldg Segment, file unchanged".format(indices))
        else:
            engine.Execute("del moves[:]", scope)
            try:
                solve(doc)
                verify_tree(len(indices))
            except Exception as error:
                raise RuntimeError("tree case {} {} {} {}: {}".format(indices, geometry, bridges, members, error))
            engine.Execute("assert len(moves)==4*len(runs(b)) and set(moves)==set(runs(b))", scope)

    case([0, 0, 0, 0], geometry="Graft")
    case([0, 1, 2, 3], bridges="Flatten", members="None")
    case([0, 1, 2, 3], simplify=True)
    case([0, 0, 0, 0])
    case([0, 1])
    case([0, 1, 2, 3], members="None", reject=True)
    case([0, 1, 2, 3, 4], reject=True)
    case([1, 2, 3, 4])
    before = path.read_bytes()
    mode.SetValue(dam, System.Enum.Parse(mode.PropertyType, "Never"))
    edges_at([4, 3, 2, 1])
    doc.NewSolution(False)
    errors = [str(e) for e in segment.RuntimeMessages(GH_RuntimeMessageLevel.Error)]
    print(
        "REPORT | reordered paths with a held Data Dam | errors {} | file {}".format(
            errors, "unchanged" if path.read_bytes() == before else "rewritten"
        )
    )
    mode.SetValue(dam, System.Enum.Parse(mode.PropertyType, "Always"))
    dam.ExpireSolution(False)
    solve(doc, full=False)
    verify_tree(4)
    print("PASS | trees | graft, flatten, simplify, repeat, reorder and recovery")


def read_models(nodes, scope):
    for key, component in (("m", "HB Model"), ("b", "HB Move"), ("loaded", "HB Load Objects")):
        scope.SetVariable(key, output(nodes[component]))


def replay(doc, folder):
    scripts = [o for o in doc.Objects if hasattr(o, "Code")]
    nodes = {o.Name: o for o in scripts}
    assert len(scripts) == 10
    directory = GH_Panel()
    directory.CreateAttributes()
    directory.UserText = folder
    doc.AddObject(directory, False)
    nodes["HB Dump Objects"].Params.Input[2].AddSource(directory)
    next(o for o in doc.Objects if isinstance(o, GH_BooleanToggle)).Value = True
    doc.Enabled = True
    solve(doc)
    (installed_file,) = Path(folder).glob("*.hbjson")
    installed = json.loads(installed_file.read_text(encoding="utf-8"))
    assert len(installed["rooms"]) == 4
    (segment,) = installed["properties"]["ph"]["bldg_segments"]
    assert len(segment["thermal_bridges"]) == 3  # -- The installed release still writes v1
    installed_file.unlink()
    print("Installed libraries wrote 4 Rooms and 3 Thermal Bridges.")
    engine, scope = isolated_engine()
    scopes = {o.Name: bind(o, engine) for o in scripts}
    # Count work inside the private engine only. Keep the actual method in the call path.
    engine.Execute(
        """
from honeybee_energy_ph.construction.thermal_bridge import PhThermalBridge
moves = []
original_move = PhThermalBridge.move
def count_move(run, *args):
    moves.append(str(run.identifier))
    return original_move(run, *args)
PhThermalBridge.move = count_move
""",
        scope,
    )
    for count in (1, 4):
        if count == 1:
            split(doc, nodes)
        else:
            add = nodes["HBPH - Add Thermal Bridges to Rooms"]
            add.Params.Input[1].RemoveAllSources()
            add.Params.Input[1].AddSource(nodes["HB Room from Solid"].Params.Output[1])
            rooms = list(nodes["HBPH - Bldg Segment"].Params.Input)[-1]
            rooms.RemoveAllSources()
            rooms.AddSource(add.Params.Output[1])
        engine.Execute("del moves[:]", scope)
        solve(doc)
        name = "HBPH - Add Thermal Bridges to Rooms"
        assert nodes[name].Params.Output[1].VolatileDataCount == count
        assert engine.Execute("honeybee_ph_rhino.__file__", scopes[name]).startswith(
            str(ROOT / "honeybee_grasshopper_ph")
        )
        read_models(nodes, scope)
        engine.Execute(CHECK, scope)
        print("PASS | Add received {} of 4 Rooms | 3 runs, 9 m, 0.90 W/K | X 0 to 10 m | file reloaded".format(count))
        partial_solves(doc, nodes, engine, scope, installed_file, count)


def run_fixture(replay_case):
    """Run one independent experiment in an empty test host."""
    # A detached GH_Document still shares the native host. Check the whole process.
    documents = list(Rhino.RhinoDoc.OpenDocuments())
    if len(documents) != 1 or documents[0].Path or documents[0].Modified or documents[0].Objects.Count:
        raise RuntimeError("Use a test-only Rhino process with one empty, unsaved document.")
    server = gh.Instances.DocumentServer
    if server.ModifiedDocumentCount or any(d.ObjectCount or d.FilePath for d in server):
        raise RuntimeError("Use a test-only Rhino process with no Grasshopper definitions open.")
    if documents[0].ModelUnitSystem != Rhino.UnitSystem.Meters:
        raise RuntimeError("Use a test document in metres.")
    if hashlib.sha256(FIXTURE.read_bytes()).hexdigest() != DIGEST:
        raise RuntimeError("Expected the unchanged Thermal Bridges - Native.gh example.")
    io = GH_DocumentIO()
    if not io.Open(str(FIXTURE)):
        raise RuntimeError("Could not open the native example.")
    try:
        with tempfile.TemporaryDirectory() as folder:
            replay_case(io.Document, folder)
    finally:
        io.Document.Dispose()


if __name__ == "__main__":
    run_fixture(replay)
