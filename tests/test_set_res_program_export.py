# -*- coding: utf-8 -*-
"""The appliances of 'HBPH - Set Residential Program' in the HBJSON and in the PHX exports.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/220
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.lib.programtypes import office_program
from honeybee_energy_ph.properties.load.people import PhDwellings
from honeybee_ph.bldg_segment import BldgSegment
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

from honeybee_ph_rhino.gh_compo_io.program.set_res_occupancy import GHCompo_SetResOccupancy
from honeybee_ph_rhino.gh_compo_io.program.set_res_program import GHCompo_CreatePHProgramSingleFamilyHome

PROCESS_LOADS = [
    "PhClothesDryer",
    "PhClothesWasher",
    "PhCooktop",
    "PhDishwasher",
    "PhFridgeFreezer",
    "PhPhiusLightingExterior",
    "PhPhiusLightingGarage",
    "PhPhiusMEL",
]


def _dwelling(igh, number: int, room_count: int) -> list[Room]:
    """The Rooms of one dwelling with 2 bedrooms and 3 people, from the components."""
    dwelling = PhDwellings(1)
    rooms = [Room.from_box("D{}_R{}".format(number, i), 4, 4, 3) for i in range(room_count)]
    for i, room in enumerate(rooms):
        room.move(room.geometry.min.__class__(number * 10, i * 10, 0))
        room.properties.energy.program_type = office_program
        room.properties.energy.people = room.properties.energy.people.duplicate()
        room.properties.energy.people.properties.ph.dwellings = dwelling
    rest = [0] * (room_count - 1)
    rooms = GHCompo_SetResOccupancy(igh, [2] + rest, [3] + rest, None, rooms).run()
    (branch,) = GHCompo_CreatePHProgramSingleFamilyHome(igh, rooms).run().Branches
    return list(branch)


def _phx_project(rooms: list[Room]) -> PhxProject:
    segment = BldgSegment()
    for room in rooms:
        room.properties.ph.ph_bldg_segment = segment
    hbjson = json.loads(json.dumps(Model("m", rooms).to_dict()))
    return convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(hbjson))


@pytest.mark.parametrize("dwellings, room_count", [(1, 1), (1, 3), (3, 1), (3, 2)])
def test_each_dwelling_exports_one_of_each_appliance(fake_igh, dwellings, room_count):
    project = _phx_project([room for i in range(dwellings) for room in _dwelling(fake_igh, i, room_count)])

    # -- PHX keeps the interior lighting of the Rooms as one device. The PHPP writer reads these PHX devices.
    (zone,) = project.variants[0].building.zones
    quantities = {type(d).__name__: d.get_quantity() for d in zone.elec_equipment_collection}
    assert quantities.pop("PhxDeviceLightingInterior") == 1
    assert list(quantities.values()) == [dwellings] * 8

    expected = sorted([1] + [dwellings] * 8)
    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    devices = [device for device in root.iter("Device") if device.find("ReferenceQuantity") is not None]
    assert sorted(int(device.findtext("Quantity")) for device in devices) == expected
    (metr_zone,) = generate_metr_json_dict(project)["lVariant"][0]["building"]["lZone"]
    assert sorted(d["quantity"] for d in metr_zone["loadsZ"]["lHomeDev"]) == expected


def test_the_rooms_of_a_dwelling_share_its_honeybee_energy_loads(fake_igh):
    (single_room,) = _dwelling(fake_igh, 0, 1)
    rooms = _dwelling(fake_igh, 1, 3)

    def watts(room):
        return {load.display_name: load.watts for load in room.properties.energy.process_loads}

    per_room = [watts(room) for room in rooms]
    assert [sorted(loads) for loads in per_room] == [PROCESS_LOADS] * 3
    assert per_room[0] == per_room[1] == per_room[2]
    for name in ("PhClothesDryer", "PhCooktop", "PhDishwasher", "PhFridgeFreezer"):  # The floor area has no effect
        assert 3 * per_room[0][name] == pytest.approx(watts(single_room)[name])
