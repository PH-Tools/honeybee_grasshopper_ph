# -*- coding: utf-8 -*-
"""A value connected for one type is not used as another input when the component's type changes.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/169
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/173

A component with too few nodes for its type names the inputs it cannot show.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/186

Each run of a component reads its own items, and a null is a blank input.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/124
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/135
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/204
"""

from __future__ import annotations

import itertools
import re
from functools import lru_cache
from struct import unpack_from
from types import SimpleNamespace
from uuid import uuid4

import pytest
from honeybee_ph_utils.enumerables import ValueNotAllowedError
from ph_gh_component_io import gh_io as shared_gh_io
from test_component_export import FOLDER, _component, _item

from honeybee_ph_rhino import gh_io
from honeybee_ph_rhino.gh_compo_io import foundations_create
from honeybee_ph_rhino.gh_compo_io.cert import Phi
from honeybee_ph_rhino.gh_compo_io.hvac import (
    create_cooling_params,
    create_space_conditioning_sys,
)
from honeybee_ph_rhino.gh_compo_io.program import create_elec_equip
from honeybee_ph_rhino.gh_compo_io.shw import create_heater, create_piping_method

# -- Each component: the function that gives its inputs, its types, and its first changing node
COMPONENTS = {
    "Create SHW Heater": (create_heater.get_component_inputs, "1234567", 1),
    "Create Cooling Params": (create_cooling_params.get_component_inputs, "1234", 1),
    "Create Space Conditioning System": (
        create_space_conditioning_sys.get_component_inputs,
        "123456",
        1,
    ),
    "Create SHW Piping Method": (create_piping_method.get_component_inputs, "1234", 1),
    "Create Foundation": (foundations_create.get_component_inputs, "12345", 2),
    "Create PH Equipment": (
        create_elec_equip.get_component_inputs,
        sorted(map(str, create_elec_equip.input_groups)),
        2,
    ),
    "PHI Certification": (Phi.get_component_inputs, ["9", "10"], 1),
}
GH_IO = {
    "honeybee_ph_rhino": gh_io,
    "ph_gh_component_io": shared_gh_io,
}  # -- Both have these functions (#55)

# -- The inputs which keep their name while the value means something else: each meaning, and the types which have it.
# -- Saved files hold these texts. To change one, add the old '<name> (<meaning>)' to the '_former_names' of the input.
MEANINGS = {
    ("Create SHW Heater", "fuel"): {"gas/oil boiler": ["2"], "wood boiler": ["3"]},
    ("Create SHW Heater", "annual_COP"): {"water heater": ["5"], "space-heating system": ["7"]},
    ("Create SHW Heater", "total_system_perf_ratio"): {"water heater": ["5"], "space-heating system": ["7"]},
    ("PHI Certification", "_building_use_type"): {"PHPP 9": ["9"], "PHPP 10": ["10"]},
    ("PHI Certification", "_primary_energy_type"): {"PHPP 9": ["9"], "PHPP 10": ["10"]},
    ("Create PH Equipment", "reference_energy_norm"): {
        "2-Year": ["1", "2"],
        "2-CEF": ["3"],
        "1-Day or 2-Year": ["4", "5", "6"],
        "1-Use": ["7"],
        "not used": ["11", "13", "14", "15", "16", "17", "18"],
    },
    ("Create PH Equipment", "energy_demand"): {
        "kWh/yr": ["1", "2", "3", "11", "17", "18"],
        "not used": ["13", "14", "15", "16"],
        "kWh/day or kWh/yr": ["4", "5", "6"],
        "kWh/use": ["7"],
    },
    ("Create PH Equipment", "energy_demand_per_use"): {
        "kWh/use": ["1", "2", "3", "7"],
        "kWh/day": ["4", "5", "6"],
        "not used": ["11", "13", "14", "15", "16", "17", "18"],
    },
}
# -- The other inputs whose help text changes with the type, and why their value can stay in use
SAME_MEANING = {
    ("Create SHW Heater", "in_conditioned_space"): "Only the words differ",
    ("Create Cooling Params", "min_coil_temp"): "Only the words differ",
    ("Create Space Conditioning System", "fuel"): "A fuel of the other boiler type is refused",
    ("Create SHW Piping Method", "pipe_diameter"): "Only the default differs",
    ("Create PH Equipment", "reference_quantity"): "One code table. The worker warns if a code does not fit the type",
    ("Create PH Equipment", "combined_energy_factor"): "Used by one type only",
    ("PHI Certification", "_ihg_type"): "The same codes",
    ("PHI Certification", "_retrofit"): "The same codes",
    ("PHI Certification", "_certification_type"): "A code of the other PHPP version is refused",
    ("PHI Certification", "_certification_class"): "A code of the other PHPP version is refused",
}
MONTHLY = "6"  # -- The heat pump type of Create Space Conditioning System with list inputs


class Goo:
    def __init__(self, value):
        self.Value = value

    def __str__(self):
        return str(self.Value)


class Data(list):
    """The values of a node: a list for each branch."""

    @property
    def PathCount(self):
        return len(self)

    def AllData(self, _skip_nulls):
        return [goo for branch in self for goo in branch]


class Generic:
    """A generic .NET method: it is called as 'method[type](...)'."""

    def __init__(self, function):
        self.function = function

    def __getitem__(self, _type):
        return self.function


class DataAccess:
    """Grasshopper's data access manager for one run. It keeps the access the nodes had when the solve began.

    A shorter input repeats its last branch, and its last item.
    """

    def __init__(self, nodes, branch=0, item=0):
        self.nodes, self.branch, self.item = nodes, branch, item
        self.access = [node.Access for node in nodes]
        self.GetData = Generic(self._get_item)
        self.GetDataList = Generic(self._get_list)

    def _get_branch(self, index, access):
        if self.access[index] != access:
            raise Exception("Can only be called on a parameter with access set to {}".format(access))
        data = self.nodes[index].VolatileData
        return data[min(self.branch, len(data) - 1)] if data else []

    def _get_item(self, index, _):
        """IronPython returns the value of a 'ref' argument beside the result."""
        branch = self._get_branch(index, "item")
        goo = branch[min(self.item, len(branch) - 1)] if branch else None
        return goo is not None, goo

    def _get_list(self, index, items):
        items.extend(self._get_branch(index, "list"))
        return bool(items)


class Node:
    """An input node of a GHPython component."""

    def __init__(self):
        self.Name = self.NickName = "-"
        self.Description = ""
        self.Access = "item"
        self.TypeHint = None
        self.InstanceGuid = uuid4()
        self.Sources = []
        self.PersistentData = Data()  # -- Values set on the node itself, with no wire

    @property
    def VolatileData(self):
        if not self.Sources:
            return self.PersistentData
        branches = itertools.zip_longest(*(source.branches for source in self.Sources), fillvalue=[])
        return Data([None if v is None else Goo(v) for values in branch for v in values] for branch in branches)

    def connect(self, *values):
        self.Sources = [source(value) for value in values]

    def connect_tree(self, *branches):
        self.Sources = [source(branches=branches)]

    def set_value(self, value):
        self.PersistentData = Data([[Goo(value)]])


@lru_cache(maxsize=None)
def scripts_with_changing_inputs():
    paths = [
        path for path in (FOLDER / "src").glob("*.py") if "setup_component_inputs(" in path.read_text(encoding="utf-8")
    ]
    return {path.stem.replace("HBPH - ", ""): path.read_text(encoding="utf-8") for path in paths}


def gh_io_of(name):
    """The 'gh_io' module which the component's script imports."""
    script = scripts_with_changing_inputs()[name]
    (package,) = re.findall(r"^\s*from (\w+) import .*\bgh_io\b", script, re.MULTILINE)
    return GH_IO[package]


@lru_cache(maxsize=None)
def node_count(name):
    """How many input nodes the component has in its '.ghuser' file."""
    archive = _component((FOLDER / "user_objects" / "HBPH - {}.ghuser".format(name)).read_bytes())
    return unpack_from("<i", archive, _item(archive, "InputCount")[1])[0]


def source(*values, branches=None):
    return SimpleNamespace(InstanceGuid=uuid4(), branches=branches or [list(values)])


class Nodes(list):
    def __getitem__(self, index):
        try:
            return super().__getitem__(index)
        except IndexError:
            raise ValueError("Index was out of range.")  # -- What IronPython raises for a .NET list


class Canvas:
    """One component with changing inputs, on a canvas."""

    def __init__(self, name, gh_io=None):
        self.gh_io = gh_io or gh_io_of(name)
        self.get_inputs, self.types, self.start = COMPONENTS[name]
        self.nodes = Nodes(Node() for _ in range(node_count(name)))
        self.warnings = []
        self.ghenv = SimpleNamespace(Component=SimpleNamespace(Params=SimpleNamespace(Input=self.nodes)))
        kernel = SimpleNamespace(GH_ParamAccess=lambda i: ["item", "list", "tree"][i])
        self.IGH = SimpleNamespace(
            ghenv=self.ghenv,
            Grasshopper=SimpleNamespace(Kernel=kernel),
            warning=self.warnings.append,
        )

    def solve(self, type_, branch=0, item=0):
        """Do what the component's script does in one run. Return the values, as the worker gets them."""
        del self.warnings[:]
        self.ghenv.DataAccessManager = DataAccess(self.nodes, branch, item)
        self.gh_io.setup_component_inputs(self.IGH, self.get_inputs(type_), _start_i=self.start)
        return self.gh_io.get_component_input_values(self.ghenv)

    def node(self, name):
        (node,) = [node for node in self.nodes if node.Name == name]
        return node

    def save_and_load(self, old_version=False):
        """Rhino 8 loads a node's label as its name. It keeps the help text, the IDs and the typed values."""
        for node in self.nodes:
            node.Name = node.NickName
            if old_version:  # -- The help text has no meanings up to v2.2.0, and no connections up to v2.1.1
                text, _, record = node.Description.partition("\n\n[connected ")
                node.Description = text.split("\n\n[input: ")[0]
                if record and old_version == "v2.2.0":
                    node.Description += "\n\n[connected " + re.sub(r" \([^;\]]*\)", "", record)

    def copy(self, with_sources=True):
        """A copy gets new IDs, as do the sources that are copied with it."""
        for node in self.nodes:
            node.InstanceGuid = uuid4()
            if with_sources:
                node.Sources = [source(branches=s.branches) for s in node.Sources]


def nothing(value):
    return value is None or value == []


def is_input(name):
    return bool(name.strip("- "))


def with_meaning(component, type_, name):
    """The name of an input with its meaning for the type, if it has one."""
    meanings = MEANINGS.get((component, name), {})
    return "".join([name] + [" ({})".format(meaning) for meaning, types in meanings.items() if type_ in types])


# ---------------------------------------------------------------------------------------------------------------------
# -- Every component


@pytest.mark.parametrize("between", [[], [None]], ids=["direct", "blank-type-between"])
@pytest.mark.parametrize("name", list(COMPONENTS))
def test_a_value_is_only_used_for_the_input_it_was_connected_to(name, between):
    get_inputs, types, start = COMPONENTS[name]
    if between and name == "Create SHW Heater":
        between = ["1"]  # -- A blank type is type 1 there

    for first, second in itertools.permutations(types, 2):
        before, after = get_inputs(first), get_inputs(second)
        for i in [i for i in before if start <= i < node_count(name) and is_input(before[i].name)]:
            canvas = Canvas(name)
            canvas.solve(first)
            canvas.nodes[i].connect("0.5")
            assert canvas.solve(first)[before[i].name] in (0.5, [0.5])

            for type_ in between:
                canvas.solve(type_)
            for _ in range(2):  # -- The names match on the second solve, and the value must still not be used
                values = canvas.solve(second)
                label = after[i].name if i in after else "-"
                case = "{}: node {}, type {} to {}".format(name, i, first, second)
                old_input, new_input = with_meaning(name, first, before[i].name), with_meaning(name, second, label)
                if new_input == old_input:
                    assert values[label] in (0.5, [0.5]) and not canvas.warnings, case
                elif is_input(label):
                    assert nothing(values[label]), case
                    assert len(canvas.warnings) == 1 and "'{}'".format(old_input) in canvas.warnings[0], case
                else:
                    assert not canvas.warnings, case
                used = [n for n, value in values.items() if is_input(n) and not nothing(value)]
                assert used in ([], [before[i].name]), case


@pytest.mark.parametrize("name", list(COMPONENTS))
def test_an_input_whose_help_text_changes_with_the_type_has_a_meaning(name):
    """If this fails: does a value still mean the same for each type? If not, give the input a '_meaning' for each type
    and add it to MEANINGS. If it does, add it to SAME_MEANING."""
    get_inputs, types, start = COMPONENTS[name]
    texts, meanings = {}, {}
    for type_ in types:
        for i, node in get_inputs(type_).items():
            if i >= start and is_input(node.name):
                texts.setdefault((i, node.name), set()).add((node.description, node.access, node.target_unit))
                meanings.setdefault(node.name, set()).add(node.meaning)

    changing = {input_name for (_, input_name), found in texts.items() if len(found) > 1}
    assert changing == {i for component, i in list(MEANINGS) + list(SAME_MEANING) if component == name}
    for input_name, found in meanings.items():
        assert found == set(MEANINGS.get((name, input_name), {None: []})), input_name


@pytest.mark.parametrize("name", list(COMPONENTS))
def test_the_component_has_a_node_for_every_input(name):
    get_inputs, types, _ = COMPONENTS[name]

    needed = 1 + max(i for type_ in types for i in get_inputs(type_))
    assert needed <= node_count(name), "Add input nodes to the component in Grasshopper and export it"


@pytest.mark.parametrize("name", list(COMPONENTS))
def test_no_label_names_two_inputs_of_a_component(name):
    """The label is what a connection belongs to, so two inputs of one component cannot share it."""
    get_inputs, types, _ = COMPONENTS[name]
    inputs = [node for type_ in types for node in get_inputs(type_).values() if is_input(node.name)]
    names = {}
    for node in inputs:
        for label in {node.name, node.nickname or node.name}.union(node.former_names):
            names.setdefault(label, set()).add(node.name)

    assert not {label: found for label, found in names.items() if len(found) > 1}


# ---------------------------------------------------------------------------------------------------------------------
# -- Several items, several branches and nulls


def each_input(name, access):
    """Yield a solved component with its type and one of its inputs, for each type and each input with the access."""
    get_inputs, types, start = COMPONENTS[name]
    for type_ in types:
        for i, node in get_inputs(type_).items():
            if start <= i < node_count(name) and is_input(node.name) and node.access == access:
                canvas = Canvas(name)
                canvas.solve(type_)
                yield canvas, type_, node.name


@pytest.mark.parametrize("name", list(COMPONENTS))
def test_each_run_reads_its_own_item(name):
    for canvas, type_, input_name in each_input(name, access=0):
        canvas.node(input_name).connect_tree(["0.1", "0.2"], ["0.3"])

        runs = [canvas.solve(type_, *run)[input_name] for run in ((0, 0), (0, 1), (1, 0))]
        assert runs == [0.1, 0.2, 0.3], (type_, input_name)


@pytest.mark.parametrize("name", list(COMPONENTS))
def test_a_null_item_is_a_blank_input(name):
    for canvas, type_, input_name in each_input(name, access=0):
        blank = canvas.solve(type_)
        canvas.node(input_name).connect_tree([None])

        assert canvas.solve(type_) == blank, (type_, input_name)


@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
def test_both_copies_of_gh_io_read_the_current_run(gh_io):
    canvas = Canvas("Create SHW Heater", gh_io)
    canvas.solve("1")
    canvas.node("display_name").connect("A")
    canvas.node("percent_coverage").connect_tree(["0.75", None, "0.25"])

    runs = [canvas.solve("1", item=i) for i in range(3)]
    assert [(run["display_name"], run["percent_coverage"]) for run in runs] == [("A", 0.75), ("A", None), ("A", 0.25)]


@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
def test_a_list_input_reads_one_branch_and_a_null_keeps_its_place(gh_io):
    canvas = Canvas("Create Space Conditioning System", gh_io)
    canvas.solve(MONTHLY)
    canvas.node("monthly_COPS").connect_tree(["4", "3"], ["2.5", "2"])
    canvas.node("monthly_temps").connect_tree([None, "-8"])

    runs = [canvas.solve(MONTHLY, branch=i) for i in range(2)]
    assert [run["monthly_COPS"] for run in runs] == [[4.0, 3.0], [2.5, 2.0]]
    assert [run["monthly_temps"] for run in runs] == [[None, -8.0], [None, -8.0]]


@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
def test_a_tree_input_is_blank_and_not_its_first_item(gh_io):
    canvas = Canvas("Create SHW Heater", gh_io)
    canvas.get_inputs = lambda type_: {2: gh_io.ComponentInput("percent_coverage", _access=2)}
    canvas.solve("1")
    canvas.node("percent_coverage").connect_tree(["0.75"], ["0.25"])

    assert canvas.solve("1")["percent_coverage"] is None


@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
def test_a_list_is_read_in_the_solve_that_makes_its_node_a_list_again(gh_io):
    canvas = Canvas("Create Space Conditioning System", gh_io)
    canvas.solve(MONTHLY)
    canvas.node("monthly_COPS").connect_tree(["4", "3"])
    canvas.solve(MONTHLY)
    canvas.solve("5")

    assert canvas.solve(MONTHLY)["monthly_COPS"] == [4.0, 3.0]


# ---------------------------------------------------------------------------------------------------------------------
# -- A component placed before Honeybee-PH gave it more nodes: a saved file keeps the old number


@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
@pytest.mark.parametrize("name", list(COMPONENTS))
def test_one_warning_names_every_input_without_a_node(name, gh_io):
    """A blank type has inputs on two components: it is type 1 of Create SHW Heater, and PHPP 9 of PHI Certification."""
    get_inputs, types, start = COMPONENTS[name]
    for type_, count in itertools.product([None] + list(types), range(start, node_count(name) + 1)):
        canvas = Canvas(name, gh_io)
        del canvas.nodes[count:]
        canvas.solve(type_)

        inputs = [node for i, node in sorted(get_inputs(type_).items()) if i >= count and is_input(node.name)]
        missing = ", ".join("'{}'".format(node.nickname or node.name) for node in inputs)
        case = "type {} with {} nodes".format(type_, count)
        assert len(canvas.warnings) == (1 if missing else 0), case
        assert not missing or "Not shown: {}. ".format(missing) in canvas.warnings[0], case


@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
def test_the_dryer_of_an_older_file_says_what_to_do(gh_io):
    """Create PH Equipment had 14 nodes up to v2.2.1, one too few for the clothes dryer."""
    canvas = Canvas("Create PH Equipment", gh_io)
    del canvas.nodes[14:]

    canvas.solve("3")
    (warning,) = canvas.warnings
    assert "'field_utilization_factor'" in warning and "Replace it with a new one from the toolbar" in warning

    canvas.solve(None)
    assert canvas.warnings == []


# ---------------------------------------------------------------------------------------------------------------------
# -- An input that keeps its name while the value means something else


@pytest.fixture(params=GH_IO.values(), ids=GH_IO.keys())
def boiler(request):
    """Create SHW Heater as an oil boiler: 'fuel' is 2, which is logs for a wood boiler."""
    canvas = Canvas("Create SHW Heater", request.param)
    canvas.solve("2")
    canvas.node("fuel").connect("2")
    assert canvas.solve("2")["fuel"] == 2.0
    return canvas


def test_the_warning_names_both_meanings(boiler):
    assert boiler.solve("3")["fuel"] is None

    (warning,) = boiler.warnings
    assert "It was set for 'fuel (gas/oil boiler)'" in warning
    assert "To use it for 'fuel (wood boiler)', disconnect the wire" in warning


def test_the_value_is_used_for_the_new_meaning_once_it_is_connected_again(boiler):
    boiler.solve("3")
    boiler.node("fuel").connect("1")

    assert boiler.solve("3")["fuel"] == 1.0
    assert boiler.warnings == []
    assert boiler.solve("2")["fuel"] is None


def test_the_label_on_the_canvas_does_not_show_the_meaning(boiler):
    node = boiler.node("fuel")
    assert (node.Name, node.NickName) == ("fuel", "fuel")


@pytest.mark.parametrize("saved", [False, True], ids=["open", "saved-and-loaded"])
def test_a_meaning_that_changes_before_the_next_solve_is_noticed(boiler, saved):
    """For example with the solver locked: connect a wire, then change the type."""
    boiler.node("fuel").connect("1")
    if saved:
        boiler.save_and_load()

    assert boiler.solve("3")["fuel"] is None
    assert len(boiler.warnings) == 1


def test_a_copy_keeps_the_meaning(boiler):
    boiler.save_and_load()
    boiler.copy()

    assert boiler.solve("3")["fuel"] is None
    assert boiler.solve("2")["fuel"] == 2.0


@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
def test_a_help_text_that_looks_like_the_record_changes_nothing(gh_io):
    canvas = Canvas("Create SHW Heater", gh_io)
    canvas.get_inputs = lambda type_: {4: gh_io.ComponentInput("fuel", "See [input: example] here.", _meaning=type_)}
    canvas.solve("oil")
    canvas.node("fuel").connect("2")

    assert canvas.solve("oil")["fuel"] == 2.0
    assert canvas.solve("wood")["fuel"] is None


@pytest.mark.parametrize("meaning", ["oil; grade 2", "oil [2]", "oil\n2"])
@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
def test_a_meaning_that_would_break_the_record_is_refused(gh_io, meaning):
    with pytest.raises(ValueError, match="cannot contain"):
        gh_io.ComponentInput("fuel", _meaning=meaning)


@pytest.mark.parametrize("given, other", [(9, 10), (10, 9)])
@pytest.mark.parametrize("name", ["_certification_type", "_certification_class"])
def test_a_certification_code_of_the_other_phpp_version_is_refused(fake_igh, name, given, other):
    def certification(version, code):
        inputs = {node.name: None for node in Phi.get_component_inputs(version).values()}
        return Phi.GHCompo_PhiCertification(fake_igh, version, dict(inputs, **{name: code})).run()

    codes = re.findall(
        r"^ +(\d+)-", {n.name: n for n in Phi.get_component_inputs(given).values()}[name].description, re.M
    )
    assert codes
    for code in codes:
        certification(given, code)
        with pytest.raises(ValueNotAllowedError):
            certification(other, code)


# ---------------------------------------------------------------------------------------------------------------------
# -- What happens to a connection that is not used


@pytest.fixture(params=GH_IO.values(), ids=GH_IO.keys())
def switched(request):
    """Create SHW Heater with a boiler efficiency still connected, now a heat pump. Node 6 is 'ambient_temp_1'."""
    canvas = Canvas("Create SHW Heater", request.param)
    canvas.solve("2")
    canvas.node("effic_at_30_perc_load").connect("0.95")
    canvas.solve("2")
    assert canvas.solve("6")["ambient_temp_1"] is None
    return canvas


def test_the_warning_names_both_inputs_and_the_way_out(switched):
    (warning,) = switched.warnings
    assert "'ambient_temp_1'" in warning and "'effic_at_30_perc_load'" in warning and "disconnect the wire" in warning


def test_the_warning_fits_what_is_on_the_node(switched):
    node = switched.node("ambient_temp_1")
    node.Sources.append(source("7"))
    switched.solve("6")
    assert "disconnect all the wires" in switched.warnings[0]

    switched.solve("2")
    node.Sources = []
    node.set_value("0.9")
    switched.solve("2")
    switched.solve("6")
    assert "clear the value" in switched.warnings[0]


def test_changing_the_type_back_uses_the_value_again(switched):
    assert switched.solve("2")["effic_at_30_perc_load"] == 0.95
    assert switched.warnings == []


def test_a_new_source_is_used(switched):
    switched.node("ambient_temp_1").connect("7")

    assert switched.solve("6")["ambient_temp_1"] == 7.0
    assert switched.warnings == []


def test_the_same_source_is_used_once_it_is_disconnected_and_connected_again(switched):
    node = switched.node("ambient_temp_1")
    sources, node.Sources = node.Sources, []
    assert switched.solve("6")["ambient_temp_1"] is None
    assert switched.warnings == []

    node.Sources = sources

    assert switched.solve("6")["ambient_temp_1"] == 0.95
    assert switched.warnings == []


def test_a_source_added_beside_the_old_one_does_not_bring_it_back(switched):
    switched.node("ambient_temp_1").Sources.append(source("7"))

    assert switched.solve("6")["ambient_temp_1"] is None
    assert len(switched.warnings) == 1


@pytest.mark.parametrize("with_sources", [True, False])
def test_the_value_stays_unused_after_a_save_and_a_copy(switched, with_sources):
    switched.save_and_load()
    assert switched.solve("6")["ambient_temp_1"] is None

    switched.copy(with_sources)

    for _ in range(2):
        assert switched.solve("6")["ambient_temp_1"] is None
        assert len(switched.warnings) == 1
    assert switched.solve("2")["effic_at_30_perc_load"] == 0.95


@pytest.mark.parametrize("old_version", [False, True], ids=["new-file", "old-file"])
@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
def test_a_type_changed_before_the_first_solve_of_a_loaded_file_is_noticed(gh_io, old_version):
    canvas = Canvas("Create SHW Heater", gh_io)
    canvas.solve("2")
    canvas.node("effic_at_30_perc_load").connect("0.95")
    canvas.solve("2")
    canvas.save_and_load(old_version)

    assert canvas.solve("6")["ambient_temp_1"] is None
    assert len(canvas.warnings) == 1


def test_a_value_set_on_the_node_itself_follows_the_same_rule(switched):
    node = switched.node("ambient_temp_2")
    switched.solve("2")
    node.set_value("0.9")
    assert switched.solve("2")["effic_at_nominal_load"] == 0.9
    assert switched.solve("6")["ambient_temp_2"] is None

    node.connect("-7")  # -- A wire replaces the node's own value, and the value is back when the wire goes
    assert switched.solve("6")["ambient_temp_2"] == -7.0
    node.Sources = []
    assert switched.solve("6")["ambient_temp_2"] is None

    node.set_value("-5")
    assert switched.solve("6")["ambient_temp_2"] == -5.0


@pytest.mark.parametrize("edited", ["part load; new\n=x]", "ambient_temp_1"])
@pytest.mark.parametrize("saved", [False, True], ids=["open", "saved-and-loaded"])
@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
def test_a_label_edited_on_the_canvas_changes_nothing(gh_io, saved, edited):
    canvas = Canvas("Create SHW Heater", gh_io)
    canvas.solve("2")
    canvas.node("effic_at_30_perc_load").connect("0.95")
    canvas.solve("2")
    canvas.nodes[6].NickName = edited
    if saved:
        canvas.save_and_load()
    assert canvas.solve("2")["effic_at_30_perc_load"] == 0.95
    assert canvas.warnings == []

    canvas.nodes[6].NickName = edited
    if saved:
        canvas.save_and_load()

    for _ in range(2):
        assert canvas.solve("6")["ambient_temp_1"] is None
        assert "'effic_at_30_perc_load'" in canvas.warnings[0]
    assert canvas.solve("2")["effic_at_30_perc_load"] == 0.95


@pytest.fixture(params=GH_IO.values(), ids=GH_IO.keys())
def mixed(request):
    """A heater node with a wire for a boiler and a wire for a heat pump, on the boiler."""
    canvas = Canvas("Create SHW Heater", request.param)
    canvas.solve("2")
    canvas.nodes[6].connect("0.95")
    canvas.solve("2")
    canvas.solve("6")
    canvas.nodes[6].Sources.append(source("7"))
    canvas.solve("6")
    canvas.solve("2")
    return canvas


@pytest.mark.parametrize("type_, input_name", [("2", "effic_at_30_perc_load"), ("6", "ambient_temp_1")])
@pytest.mark.parametrize("kept, value", [(0, 0.95), (1, 7.0)])
def test_each_wire_of_a_copy_keeps_its_input(mixed, type_, input_name, kept, value):
    mixed.copy()
    assert mixed.solve("2")["effic_at_30_perc_load"] is None

    mixed.nodes[6].Sources = [mixed.nodes[6].Sources[kept]]

    belongs = kept == ["2", "6"].index(type_)
    assert mixed.solve(type_)[input_name] == (value if belongs else None)
    assert len(mixed.warnings) == (0 if belongs else 1)


@pytest.mark.parametrize("kept", [0, 1])
def test_a_copy_without_all_its_wires_does_not_guess(mixed, kept):
    mixed.copy()
    mixed.nodes[6].Sources = [mixed.nodes[6].Sources[kept]]  # -- Pasted in another file, one source was not copied

    for type_, input_name in [("2", "effic_at_30_perc_load"), ("6", "ambient_temp_1"), ("2", "effic_at_30_perc_load")]:
        assert mixed.solve(type_)[input_name] is None
        assert "It was set for another input" in mixed.warnings[0]

    mixed.nodes[6].connect("0.9")
    assert mixed.solve("2")["effic_at_30_perc_load"] == 0.9


# ---------------------------------------------------------------------------------------------------------------------
# -- Saved files keep their connections


@pytest.mark.parametrize("old_version", [False, True], ids=["new-file", "old-file"])
def test_a_label_that_is_not_the_name_survives_a_save(old_version):
    """Create PH Equipment shows 'MEF' for 'modified_energy_factor'. After a load, 'MEF' is also the node's name."""
    canvas = Canvas("Create PH Equipment")
    canvas.solve("2")
    canvas.node("modified_energy_factor").connect("2.7")
    canvas.solve("2")
    canvas.save_and_load(old_version)

    assert canvas.solve("2")["modified_energy_factor"] == 2.7
    assert canvas.warnings == []


@pytest.mark.parametrize(
    "type_, old, new",
    [
        ("5", "annual_system_perf_ratio", "total_system_perf_ratio"),
        ("7", "annual_system_perf_ratio", "total_system_perf_ratio"),
        ("6", "rated_COP_at_T1", "COP_1"),
        ("6", "rated_COP_at_T2", "COP_2"),
        ("6", "temp_T1", "ambient_temp_1"),
        ("6", "temp_T2", "ambient_temp_2"),
    ],
)
def test_a_file_saved_before_an_input_was_renamed_keeps_its_value(type_, old, new):
    canvas = Canvas("Create SHW Heater")
    canvas.solve(type_)
    node = canvas.node(new)
    node.Name = node.NickName = old
    node.connect("3")

    assert canvas.solve(type_)[new] == 3.0
    assert canvas.warnings == []


@pytest.mark.parametrize("version", ["v2.1.1", "v2.2.0", None], ids=["v2.1.1", "v2.2.0", "new"])
@pytest.mark.parametrize("name, input_name", list(MEANINGS))
def test_a_file_saved_before_an_input_had_a_meaning_keeps_its_value(name, input_name, version):
    """The value belongs to the type of the first solve. After that, a change of type is noticed."""
    for (_, (first, *_)), (_, (second, *_)) in itertools.permutations(MEANINGS[name, input_name].items(), 2):
        canvas = Canvas(name)
        canvas.solve(first)
        canvas.node(input_name).connect("10")
        canvas.solve(first)
        canvas.save_and_load(version)
        case = "type {} to {}".format(first, second)

        for _ in range(2):
            assert canvas.solve(first)[input_name] == 10.0 and not canvas.warnings, case
        assert canvas.solve(second)[input_name] is None and len(canvas.warnings) == 1, case
        assert canvas.solve(first)[input_name] == 10.0, case


def test_a_list_input_reads_as_an_empty_list():
    canvas = Canvas("Create Space Conditioning System")
    canvas.solve("5")
    canvas.node("annual_COP").connect("3")
    canvas.solve("5")

    assert canvas.solve(MONTHLY)["monthly_COPS"] == []
    assert len(canvas.warnings) == 1


@pytest.mark.parametrize("gh_io", GH_IO.values(), ids=GH_IO.keys())
def test_an_input_from_an_older_package_works(gh_io):
    """The installers of v2.1.0 and earlier pair their own inputs, without labels, with a new 'ph_gh_component_io'."""
    canvas = Canvas("Create SHW Heater", gh_io)
    names = {"a": "capacity", "b": "energy_demand"}
    canvas.get_inputs = lambda type_: {
        1: SimpleNamespace(name=names[type_], description="", access=0, type_hint=None),
    }
    canvas.solve("a")
    canvas.node("capacity").connect("12")

    assert canvas.solve("a")["capacity"] == 12.0
    assert canvas.solve("b")["energy_demand"] is None
