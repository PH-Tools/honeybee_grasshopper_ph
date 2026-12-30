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
from ladybug_geometry.geometry3d.pointvector import Vector3D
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


def _dwellings(igh, count: int, room_count: int, segments: list[BldgSegment] | None = None) -> list[list[Room]]:
    """Dwellings with 2 bedrooms and 3 people each, from one run of the components on Rooms in a mixed order.

    'segments' has the building segment of each Room of a dwelling. The default is one segment for all Rooms.
    """
    dwellings = [PhDwellings(1) for _ in range(count)]
    segments = segments or [BldgSegment()] * room_count
    rooms = []
    for j in range(room_count):
        for i, dwelling in enumerate(dwellings):
            room = Room.from_box("D{}_R{}".format(i, j), 4, 4, 3)
            room.move(Vector3D(i * 10, j * 10, 0))
            room.properties.ph.ph_bldg_segment = segments[j]
            room.properties.energy.program_type = office_program
            room.properties.energy.people = room.properties.energy.people.duplicate()
            room.properties.energy.people.properties.ph.dwellings = dwelling
            rooms.append(room)
    rest = [0] * (count * (room_count - 1))
    rooms = GHCompo_SetResOccupancy(igh, [2] * count + rest, [3] * count + rest, None, rooms).run()
    return [list(branch) for branch in GHCompo_CreatePHProgramSingleFamilyHome(igh, rooms).run().Branches]


def _phx_project(dwellings: list[list[Room]]) -> PhxProject:
    hbjson = json.loads(json.dumps(Model("m", [room for rooms in dwellings for room in rooms]).to_dict()))
    return convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(hbjson))


def _quantities(project: PhxProject) -> dict[str, int]:
    (variant,) = project.variants
    (zone,) = variant.building.zones
    return {type(device).__name__: device.get_quantity() for device in zone.elec_equipment_collection}


@pytest.mark.parametrize("dwellings, room_count", [(1, 1), (1, 3), (3, 1), (3, 2)])
def test_each_dwelling_exports_one_of_each_appliance(fake_igh, dwellings, room_count):
    project = _phx_project(_dwellings(fake_igh, dwellings, room_count))

    # -- PHX keeps the interior lighting of the Rooms as one device
    quantities = _quantities(project)
    assert quantities.pop("PhxDeviceLightingInterior") == 1
    assert list(quantities.values()) == [dwellings] * 8

    expected = sorted([1] + [dwellings] * 8)
    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    devices = [device for device in root.iter("Device") if device.find("ReferenceQuantity") is not None]
    assert sorted(int(device.findtext("Quantity")) for device in devices) == expected
    (metr_zone,) = generate_metr_json_dict(project)["lVariant"][0]["building"]["lZone"]
    assert sorted(d["quantity"] for d in metr_zone["loadsZ"]["lHomeDev"]) == expected


def test_a_first_room_outside_the_certified_segment_does_not_take_the_appliances(fake_igh):
    basement, house = BldgSegment(), BldgSegment()
    basement.is_certified = False

    project = _phx_project(_dwellings(fake_igh, 1, 3, [basement, house, house]))

    assert list(_quantities(project).values()) == [1] * 9


def test_a_crawlspace_adds_no_appliances_to_the_export(fake_igh):
    """https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/221"""
    segment = BldgSegment()
    dwellings = _dwellings(fake_igh, 1, 2, [segment, segment])
    crawlspace = Room.from_box("Crawlspace", 4, 4, 3)
    crawlspace.move(Vector3D(0, 0, -10))
    crawlspace.properties.ph.ph_bldg_segment = segment
    ((crawlspace,),) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, [crawlspace]).run().Branches

    assert list(_quantities(_phx_project([[crawlspace]] + dwellings)).values()) == [1] * 9


def test_the_rooms_of_a_dwelling_share_its_honeybee_energy_loads(fake_igh):
    ((single_room,),) = _dwellings(fake_igh, 1, 1)
    (rooms,) = _dwellings(fake_igh, 1, 3)

    def watts(room):
        return {load.display_name: load.watts for load in room.properties.energy.process_loads}

    per_room = [watts(room) for room in rooms]
    assert [sorted(loads) for loads in per_room] == [PROCESS_LOADS] * 3
    assert per_room[0] == per_room[1] == per_room[2]
    for name in ("PhClothesDryer", "PhCooktop", "PhDishwasher", "PhFridgeFreezer"):  # The floor area has no effect
        assert 3 * per_room[0][name] == pytest.approx(watts(single_room)[name])
