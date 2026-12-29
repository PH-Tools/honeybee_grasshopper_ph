# -*- coding: utf-8 -*-
"""Create PV System sets where an array is, and how its utilization is found.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/163
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

from honeybee_ph_rhino.gh_compo_io.hvac.add_renewable_system import GHCompo_AddRenewableEnergyDevices
from honeybee_ph_rhino.gh_compo_io.hvac.create_pv_system import GHCompo_CreatePVDevice

HBJSON_KEYS = ("location_type", "onsite_utilization_type", "offsite_utilization_type")


def _pv(igh, *choices, utilization_factor=None):
    return GHCompo_CreatePVDevice(igh, "Roof", 1000.0, 6.5, utilization_factor, *choices).run()


def _model_dict(igh, *choices) -> dict:
    rooms = GHCompo_AddRenewableEnergyDevices(igh, [_pv(igh, *choices)], [Room.from_box("House", 4, 4, 3)]).run()
    return json.loads(json.dumps(Model("m", rooms).to_dict()))


def _hbjson_choices(igh, *choices) -> list:
    (device,) = _model_dict(igh, *choices)["properties"]["ph_hvac"]["renewable_devices"]
    return [device[key] for key in HBJSON_KEYS]


@pytest.mark.parametrize(
    "choices, expected",
    [
        (("1-On-Site", "1-User Defined", None), [1, 1, None]),
        ((1, 2, None), [1, 2, None]),
        (("2-Off-Site", None, "1-Directly Owned"), [2, None, 1]),
        ((2.0, None, 2.0), [2, None, 2]),
        (("2", None, "3"), [2, None, 3]),
        (("2.0", None, "4 - RECs"), [2, None, 4]),
        (("1-onsite", "2-calculator", None), [1, 2, None]),
    ],
)
def test_each_option_reaches_the_hbjson(fake_igh, choices, expected):
    assert _hbjson_choices(fake_igh, *choices) == expected
    assert fake_igh.warnings == []


# -- PHX writes METr 1, 1, 2 and WUFI 1, 2, 1 for unset choices: each choice also needs a case which differs from both.
@pytest.mark.parametrize(
    "choices, metr, wufi",
    [
        ((), [1, 1, 2], ["1", "2", "1"]),
        ((None, "", "None"), [1, 1, 2], ["1", "2", "1"]),
        (("1", "2"), [1, 2, 2], ["1", "2", "1"]),
        (("1", "1"), [1, 1, 2], ["1", "1", "1"]),
        (("2", None, "3"), [2, 1, 3], ["2", "2", "3"]),
    ],
    ids=["saved component", "nothing connected", "calculator", "user defined", "off-site"],
)
def test_the_choices_reach_metr_and_wufi(fake_igh, choices, metr, wufi):
    project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(_model_dict(fake_igh, *choices)))

    systems = generate_metr_json_dict(project)["lVariant"][0]["HVAC"]["lSystem"]
    (device,) = [d for s in systems for d in s["lDevice"] if d["typeDev"] == 10]
    assert [device[key] for key in ("sitePV", "suPV", "ouPV")] == metr

    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    (params,) = [d.find("PH_Parameters") for d in root.iter("Device") if d.findtext("TypeDevice") == "10"]
    tags = ("SelectionLocation", "SelectionOnSiteUtilization", "SelectionUtilization")
    assert [params.findtext(tag) for tag in tags] == wufi


@pytest.mark.parametrize("value", [0, 3, 1.5, "12", "on-site", True, "-1"])
def test_an_unknown_option_lists_the_valid_ones(fake_igh, value):
    with pytest.raises(ValueError, match=r"'location_' is not supported(.|\n)*1-On-Site\n2-Off-Site"):
        _pv(fake_igh, value)
    with pytest.raises(ValueError, match=r"'onsite_utilization_' is(.|\n)*1-User Defined\n2-PV Utilization Calculator"):
        _pv(fake_igh, None, value)


@pytest.mark.parametrize(
    "choices", [("1-Off-Site",), ("2-on site",), (None, "1-PV Utilization Calculator"), (2, None, "2-RECs")]
)
def test_a_number_with_the_name_of_another_option_is_refused(fake_igh, choices):
    with pytest.raises(ValueError, match="is not supported"):
        _pv(fake_igh, *choices)


def test_an_unknown_offsite_utilization_lists_the_valid_ones(fake_igh):
    with pytest.raises(
        ValueError, match=r"'offsite_utilization_' is(.|\n)*1-Directly Owned\n2-Community\n3-.*\n4-RECs"
    ):
        _pv(fake_igh, 2, None, 5)


@pytest.mark.parametrize(
    "choices, utilization_factor, message",
    [
        ((None, 2), 0.8, "_utilization_factor is not used"),
        ((2, 2, 1), None, "onsite_utilization_ is not used"),
        ((None, None, 1), None, "offsite_utilization_ is not used"),
        ((2,), None, "Set the offsite_utilization_"),
    ],
)
def test_an_input_which_is_not_used_or_is_missing_warns(fake_igh, choices, utilization_factor, message):
    _pv(fake_igh, *choices, utilization_factor=utilization_factor)

    assert len(fake_igh.warnings) == 1 and message in fake_igh.warnings[0]
