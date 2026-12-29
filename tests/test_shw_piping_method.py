# -*- coding: utf-8 -*-
"""Create SHW Piping Method sets the hot water piping calculation method of an SHW System.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/106
"""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from ladybug_geometry.geometry3d import Face3D, Point3D
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

from honeybee_ph_rhino.gh_compo_io.shw.apply_shw import GHCompo_ApplySHWSys
from honeybee_ph_rhino.gh_compo_io.shw.create_piping_method import (
    GHCompo_CreateSHWPipingMethod,
    get_component_inputs,
    valid_methods,
)
from honeybee_ph_rhino.gh_compo_io.shw.create_system import GHCompo_CreateSHWSystem


def _method(igh, method, **inputs):
    return GHCompo_CreateSHWPipingMethod(igh, method, inputs).run()


def _model_dict(igh, *piping_method) -> dict:
    """The HBJSON of a one-room model with an SHW System, as the components build it."""
    room = Room.from_box("House", 4, 4, 3)
    segment = SpaceFloorSegment()
    segment.geometry = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 4, 0), Point3D(0, 4, 0)])
    volume = SpaceVolume()
    volume.floor = SpaceFloor()
    volume.floor.add_floor_segment(segment)
    volume.avg_ceiling_height = 3.0
    space = Space(room)
    space.add_new_volumes(volume)
    room.properties.ph.add_new_space(space)

    system = GHCompo_CreateSHWSystem(igh, "DHW", None, None, None, None, [], [], None, [], *piping_method).run()
    return json.loads(json.dumps(Model("m", GHCompo_ApplySHWSys(system, [room]).run()).to_dict()))


def _system_dict(igh, *piping_method) -> dict:
    (system,) = _model_dict(igh, *piping_method)["properties"]["ph_hvac"]["hot_water_systems"]
    return system


# ---------------------------------------------------------------------------------------------------------------------
# -- To the HBJSON


@pytest.mark.parametrize(
    "method, inputs, expected",
    [
        (
            "1-Simplified individual pipes",
            {"length": "100 ft", "pipe_diameter": "0.5 in"},
            {
                "type": "PhHwPipingMethodIndividualPipes",
                "length_m": pytest.approx(30.48),
                "pipe_diameter_mm": pytest.approx(12.7),
            },
        ),
        (
            "2",
            {"pipe_material": "6-PEX", "pipe_diameter": 19.05, "num_bathrooms": 3.0},
            {
                "type": "PhHwPipingMethodSimplifiedCalculator",
                "pipe_material": "6-PEX",
                "pipe_diameter_mm": 19.05,
                "num_bathrooms": 3,
            },
        ),
        (
            3,
            {
                "fixture_effectiveness": "3-User defined",
                "fixture_effectiveness_value": 0.8,
                "all_pipes_insulated": False,
                "units_or_floors": 1.0,
            },
            {
                "type": "PhHwPipingMethodCalculator",
                "basis": "unit",
                "fixture_effectiveness": "3-USER_DEFINED",
                "fixture_effectiveness_value": 0.8,
                "all_pipes_insulated": False,
                "units_or_floors": "1-PH_CASE",
            },
        ),
        (
            4.0,
            {},
            {
                "type": "PhHwPipingMethodCalculator",
                "basis": "floor",
                "fixture_effectiveness": "2-LOW_FLOW",
                "fixture_effectiveness_value": 1.0,
                "all_pipes_insulated": True,
                "units_or_floors": "2-USER_DEFINED",
            },
        ),
    ],
)
def test_each_method_reaches_the_hbjson_with_its_inputs(fake_igh, method, inputs, expected):
    assert _system_dict(fake_igh, _method(fake_igh, method, **inputs))["piping_method"] == expected
    assert fake_igh.warnings == []


@pytest.mark.parametrize("piping_method", [(), (None,)], ids=["saved-component", "nothing-connected"])
def test_no_method_writes_no_key(fake_igh, piping_method):
    assert "piping_method" not in _system_dict(fake_igh, *piping_method)


def test_individual_pipes_without_inputs_leave_the_drawn_piping_to_set_them(fake_igh):
    method = _method(fake_igh, "1", length="None", pipe_diameter=None)  # -- A null item arrives as the text "None"

    assert (method.length_m, method.pipe_diameter_mm) == (None, None)


def test_the_system_owns_a_copy_of_the_method(fake_igh):
    method = _method(fake_igh, "3")
    system = GHCompo_CreateSHWSystem(fake_igh, "DHW", None, None, None, None, [], [], None, [], method).run()

    method.all_pipes_insulated = False

    assert system.piping_method.all_pipes_insulated is True


# ---------------------------------------------------------------------------------------------------------------------
# -- To the METr JSON and the WUFI XML


@pytest.mark.parametrize(
    "selection, number, effectiveness", [("1-Standard flow", 1, 1.0), ("2-Low flow", 2, 0.95)], ids=["standard", "low"]
)
def test_fixture_effectiveness_reaches_metr_and_wufi(fake_igh, selection, number, effectiveness):
    method = _method(fake_igh, "3", fixture_effectiveness=selection)
    project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(_model_dict(fake_igh, method)))

    (system,) = generate_metr_json_dict(project)["lVariant"][0]["HVAC"]["lSystem"]
    distribution = json.loads(json.dumps(system, default=vars))["distrib"]
    assert (distribution["cmpW"], distribution["sfeW"], distribution["hwfeW"]) == (3, number, effectiveness)
    wufi_xml = generate_WUFI_XML_from_object(project)
    assert "<CalculationMethodIndividualPipes>3<" in wufi_xml
    assert "<SelectionhotWaterFixtureEff>{}<".format(number) in wufi_xml
    assert "<HotWaterFixtureEffectiveness>{}<".format(effectiveness) in wufi_xml


# ---------------------------------------------------------------------------------------------------------------------
# -- Input nodes and messages

CALCULATOR_INPUTS = ["fixture_effectiveness", "fixture_effectiveness_value", "all_pipes_insulated", "units_or_floors"]


@pytest.mark.parametrize(
    "method, names",
    [
        (valid_methods[0], ["pipe_diameter", "length"]),
        (valid_methods[1], ["pipe_diameter", "pipe_material", "num_bathrooms"]),
        (valid_methods[2], CALCULATOR_INPUTS),
        (valid_methods[3], CALCULATOR_INPUTS),
        (None, []),
    ],
)
def test_the_method_sets_the_input_nodes(method, names):
    inputs = get_component_inputs(method)

    assert [inputs[i].name for i in sorted(inputs)] == names


@pytest.mark.parametrize("material", ["1", "2-COPPER_L", "6"])
def test_a_pipe_material_left_connected_never_sets_the_fixtures(fake_igh, material):
    (node,) = [i for i, node in get_component_inputs("2").items() if node.name == "pipe_material"]

    method = _method(fake_igh, "3", **{get_component_inputs("3")[node].name: material})

    assert method.fixture_effectiveness.number == 2
    assert "is not used" in fake_igh.warnings[0]


def test_a_blank_method_asks_for_one(fake_igh):
    assert _method(fake_igh, None) is None
    assert "Set the '_method'" in fake_igh.warnings[0]


@pytest.mark.parametrize("method", ["5", 0, 13, 3.5, True, "unit"])
def test_an_unknown_method_is_refused(fake_igh, method):
    with pytest.raises(ValueError, match="is not supported"):
        _method(fake_igh, method)


@pytest.mark.parametrize("diameter", [0.5, 2.0, "8"], ids=["inches", "size-number", "size-number-text"])
def test_a_diameter_that_is_not_in_mm_is_refused(fake_igh, diameter):
    with pytest.raises(ValueError, match="Input the size with its units"):
        _method(fake_igh, "2", pipe_diameter=diameter)


@pytest.mark.parametrize("diameter, warnings", [("0.25 in", 1), ("0.375 in", 0), ("2 in", 0), ("3 in", 1)])
def test_a_diameter_outside_the_wufi_sizes_warns(fake_igh, diameter, warnings):
    _method(fake_igh, "2", pipe_diameter=diameter)

    assert len(fake_igh.warnings) == warnings


@pytest.mark.parametrize("value, expected", [(0.0, False), (1.0, True), ("False", False), (True, True)])
def test_all_pipes_insulated_takes_every_form_of_a_boolean(fake_igh, value, expected):
    assert _method(fake_igh, "3", all_pipes_insulated=value).all_pipes_insulated is expected


def test_a_number_for_all_pipes_insulated_is_refused(fake_igh):
    with pytest.raises(ValueError, match="must be True or False"):
        _method(fake_igh, "3", all_pipes_insulated=2.0)


def test_user_defined_effectiveness_needs_its_value(fake_igh):
    with pytest.raises(ValueError, match="Set the 'fixture_effectiveness_value'"):
        _method(fake_igh, "3", fixture_effectiveness="3")


def test_an_unused_effectiveness_value_warns(fake_igh):
    method = _method(fake_igh, "3", fixture_effectiveness="2", fixture_effectiveness_value=0.8)

    assert method.fixture_effectiveness.number == 2
    assert "0.8 is not used" in fake_igh.warnings[0]


def test_the_system_names_the_component_when_given_a_bare_number(fake_igh):
    with pytest.raises(ValueError, match="HBPH - Create SHW Piping Method"):
        _system_dict(fake_igh, 3)
