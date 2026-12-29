# -*- coding: utf-8 -*-
"""The SHW components check the pipe diameters they are given.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/166
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ElementTree

import pytest
from honeybee.model import Model
from honeybee.room import Room
from ladybug_geometry.geometry3d.line import LineSegment3D
from ladybug_geometry.geometry3d.pointvector import Point3D
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.enums.hvac import PhxHotWaterPipingInchDiameterType
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

from honeybee_ph_rhino.gh_compo_io.shw._pipe_diameter import LISTED_SIZES, MM_PER_INCH, nearest_listed_size
from honeybee_ph_rhino.gh_compo_io.shw.apply_shw import GHCompo_ApplySHWSys
from honeybee_ph_rhino.gh_compo_io.shw.create_pipe_branches import GHCompo_CreateSHWBranchPipes
from honeybee_ph_rhino.gh_compo_io.shw.create_pipe_fixtures import GHCompo_CreateSHWFixturePipes
from honeybee_ph_rhino.gh_compo_io.shw.create_pipe_trunks import GHCompo_CreateSHWTrunkPipes
from honeybee_ph_rhino.gh_compo_io.shw.create_piping_method import GHCompo_CreateSHWPipingMethod
from honeybee_ph_rhino.gh_compo_io.shw.create_recirc_pipes import GHCompo_CreateSHWRecircPipes
from honeybee_ph_rhino.gh_compo_io.shw.create_system import GHCompo_CreateSHWSystem


def _lines(count):
    return [LineSegment3D.from_end_points(Point3D(0, y, 0), Point3D(3, y, 0)) for y in range(count)]


def _fixtures(igh, diameters, count=1):
    return GHCompo_CreateSHWFixturePipes(igh, [], [], diameters, _lines(count), []).run()


def _branches(igh, diameters, count=1, fixtures=()):
    return GHCompo_CreateSHWBranchPipes(igh, fixtures, [], [], diameters, _lines(count), []).run()


def _trunks(igh, diameters, count=1, branches=()):
    return GHCompo_CreateSHWTrunkPipes(igh, branches, [], [], [], [], diameters, _lines(count), []).run()


def _recirc(igh, diameters, count=1):
    return GHCompo_CreateSHWRecircPipes(igh, _lines(count), [], diameters, [], [], [], [], [], []).run()


def _hbjson_diameters(pipes):
    """The diameter of each pipe in the HBJSON."""
    elements = [getattr(pipe, "pipe_element", pipe).to_dict() for pipe in pipes]
    return [segment["diameter_mm"] for element in elements for segment in element["segments"].values()]


EXPORTED_PIPES = [_fixtures, _branches, _trunks]
ALL_PIPES = EXPORTED_PIPES + [_recirc]


# ---------------------------------------------------------------------------------------------------------------------
# -- The listed sizes are the ones in PHX


def test_the_listed_sizes_are_the_phx_sizes():
    assert [inches for _, inches in LISTED_SIZES] == [size.name_as_float for size in PhxHotWaterPipingInchDiameterType]


# -- Halfway between two listed sizes: (inches, the smaller size)
MIDPOINTS = [
    (0.4375, "3/8 in (9.525 mm)"),
    (0.5625, "1/2 in (12.7 mm)"),
    (0.6875, "5/8 in (15.875 mm)"),
    (0.875, "3/4 in (19.05 mm)"),
    (1.125, "1 in (25.4 mm)"),
    (1.375, "1-1/4 in (31.75 mm)"),
    (1.75, "1-1/2 in (38.1 mm)"),
]
MIDPOINTS_MM = [inches * MM_PER_INCH for inches, _ in MIDPOINTS]


# -- 2.85755 cm in mm. At the end of the halfway tolerance, where a comparison in mm gives another size than PHX
CUTOFF_MM = 28.575499999999998


@pytest.mark.parametrize(
    "diameter_mm",
    [6.35, 11.0, 14.2, 14.4, 16.0, 20.0, 22.215, 22.235, 28.0, CUTOFF_MM, 44.4, 44.5, 76.2] + MIDPOINTS_MM,
)
def test_the_nearest_size_is_the_one_phx_exports(diameter_mm):
    _, nearest_mm = nearest_listed_size(diameter_mm)

    # -- Both the WUFI-Passive and the METr export use 'nearest_key_from_mm'. PHX before 2.1.71 does not have it.
    phx_size = PhxHotWaterPipingInchDiameterType.nearest_key_from_mm(diameter_mm)
    assert nearest_mm == phx_size.name_as_float * MM_PER_INCH


# ---------------------------------------------------------------------------------------------------------------------
# -- The pipe components


@pytest.mark.parametrize("create", ALL_PIPES)
@pytest.mark.parametrize("units", ["in", "mm"])
def test_a_listed_size_with_its_units_gives_no_message(fake_igh, create, units):
    sizes = [inches if units == "in" else inches * MM_PER_INCH for _, inches in LISTED_SIZES]

    pipes = create(fake_igh, ["{:g} {}".format(size, units) for size in sizes], len(sizes))

    assert _hbjson_diameters(pipes) == pytest.approx([inches * MM_PER_INCH for _, inches in LISTED_SIZES])
    assert fake_igh.warnings == []


@pytest.mark.parametrize("create", ALL_PIPES)
def test_a_size_rounded_to_a_tenth_of_a_millimeter_is_listed(fake_igh, create):
    create(fake_igh, ["9.5", "15.9 mm", "19.1 mm", "31.8 mm"], 4)

    assert fake_igh.warnings == []


@pytest.mark.parametrize("create", ALL_PIPES)
@pytest.mark.parametrize("diameter", ["16 mm", "16", "1.6 cm"])
def test_an_unlisted_size_is_kept_and_warns_once(fake_igh, create, diameter):
    pipes = create(fake_igh, [diameter], 3)

    assert _hbjson_diameters(pipes) == pytest.approx([16.0] * 3)
    (warning,) = fake_igh.warnings
    assert "16 mm" in warning and "5/8 in (15.875 mm)" in warning
    assert ("WUFI" in warning) is (create is not _recirc)  # -- They do not get the size of a recirculation pipe


def test_each_different_unlisted_size_warns(fake_igh):
    _fixtures(fake_igh, ["16 mm", "20 mm", "16 mm", "0.5 in"], 4)

    assert ["16 mm" in w for w in fake_igh.warnings] == [True, False]


@pytest.mark.parametrize("create", ALL_PIPES)
@pytest.mark.parametrize("diameter", ["1", "2", "8", "0.5", 0.0127, 2.0, 0.00001])
def test_a_small_number_without_units_is_refused(fake_igh, create, diameter):
    with pytest.raises(ValueError, match="Input the size with its units.*replace the list"):
        create(fake_igh, [diameter])


@pytest.mark.parametrize("create", ALL_PIPES)
@pytest.mark.parametrize("diameter", ["0 mm", "-0.5 in"])
def test_a_diameter_that_is_not_more_than_0_is_refused(fake_igh, create, diameter):
    with pytest.raises(ValueError, match="must be more than 0"):
        create(fake_igh, [diameter])


@pytest.mark.parametrize("inches, smaller_size", MIDPOINTS)
@pytest.mark.parametrize("units", ["in", "mm"])
def test_a_size_halfway_names_only_the_smaller_listed_size(fake_igh, units, inches, smaller_size):
    _fixtures(fake_igh, ["{} {}".format(inches if units == "in" else inches * MM_PER_INCH, units)])

    (warning,) = fake_igh.warnings
    assert warning.endswith("WUFI-Passive and METr will get the nearest size: {}.".format(smaller_size))


def test_the_error_names_each_small_number_once(fake_igh):
    with pytest.raises(ValueError, match="diameter of 2, 0.5 is too small"):
        _fixtures(fake_igh, ["2", "0.5", "12.7 mm", "2"], 4)


@pytest.mark.parametrize("create", ALL_PIPES)
def test_a_small_size_with_its_units_is_not_refused(fake_igh, create):
    assert _hbjson_diameters(create(fake_igh, ["6 mm"])) == [6.0]
    assert "3/8 in" in fake_igh.warnings[0]


def test_no_diameter_takes_the_default(fake_igh):
    assert [_hbjson_diameters(create(fake_igh, [])) for create in ALL_PIPES] == [[12.7], [12.7], [12.7], [25.4]]
    assert fake_igh.warnings == []


# ---------------------------------------------------------------------------------------------------------------------
# -- Create SHW Piping Method


@pytest.mark.parametrize("method, warnings", [("1", 0), ("2", 1)])
def test_only_method_2_warns_about_an_unlisted_size(fake_igh, method, warnings):
    piping_method = GHCompo_CreateSHWPipingMethod(fake_igh, method, {"pipe_diameter": "16 mm"}).run()

    assert piping_method.pipe_diameter_mm == 16.0
    assert len(fake_igh.warnings) == warnings


@pytest.mark.parametrize("method", ["1", "2"])
def test_both_methods_refuse_a_small_number_without_units(fake_igh, method):
    with pytest.raises(ValueError, match="Input the size with its units.*replace the list"):
        GHCompo_CreateSHWPipingMethod(fake_igh, method, {"pipe_diameter": "2"}).run()


# ---------------------------------------------------------------------------------------------------------------------
# -- To the METr JSON and the WUFI XML


@pytest.mark.parametrize("size", list(PhxHotWaterPipingInchDiameterType), ids=[label for label, _ in LISTED_SIZES])
def test_each_listed_size_reaches_metr_and_wufi(fake_igh, size):
    diameter = ["{:g} mm".format(size.name_as_float * MM_PER_INCH)]
    fixtures = _fixtures(fake_igh, diameter)
    trunks = _trunks(fake_igh, diameter, branches=_branches(fake_igh, diameter, fixtures=fixtures))
    system = GHCompo_CreateSHWSystem(fake_igh, "DHW", None, None, None, None, [], trunks, None, []).run()
    model = Model("m", GHCompo_ApplySHWSys(system, [Room.from_box("House", 4, 4, 3)]).run())
    project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(json.loads(json.dumps(model.to_dict()))))

    (metr_system,) = generate_metr_json_dict(project)["lVariant"][0]["HVAC"]["lSystem"]
    (trunk,) = json.loads(json.dumps(metr_system, default=vars))["distrib"]["lTruncW"]
    (branch,) = trunk["lBranchW"]
    (twig,) = branch["lTwigW"]
    assert [pipe["pdW"] for pipe in (trunk, branch, twig)] == [size.value] * 3
    wufi = ElementTree.fromstring(generate_WUFI_XML_from_object(project))
    assert [node.text for node in wufi.iter("PipingDiameter")] == [str(size.value)] * 3
