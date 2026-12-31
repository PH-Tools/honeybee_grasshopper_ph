# -*- coding: utf-8 -*-
"""The exported appliances do not depend on the order of the components on the canvas.

Most definitions use 'HBPH - Bldg Segment' after the component that adds the appliances. Both orders must work, also when
a part of the dwelling is in a Building Segment that is not certified.
"""

from __future__ import annotations

import itertools
import json
from typing import Callable

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.lib.programtypes import office_program
from honeybee_energy_ph.properties.load.people import PhDwellings
from ladybug_geometry.geometry3d.pointvector import Point3D
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model

from honeybee_ph_rhino.gh_compo_io.building_segment import GHCompo_BuildingSegment
from honeybee_ph_rhino.gh_compo_io.program.add_process_equip import GHCompo_AddProcessEquip
from honeybee_ph_rhino.gh_compo_io.program.set_phius_mf_res import GHCompo_SetPhiusMFResidentialRoomLoads
from honeybee_ph_rhino.gh_compo_io.program.set_res_program import GHCompo_CreatePHProgramSingleFamilyHome

APPLIANCES = ["ClothesDryer", "ClothesWasher", "Cooktop", "Dishwasher", "FridgeFreezer"]
ROOMS = ["Basement", "Living", "Bedrooms"]
Step = Callable[[list[Room]], list[Room]]


def _bldg_segment(igh, outside: str | None) -> Step:
    """'Bldg Segment' on all the Rooms, or twice: once for the Room outside the certified segment."""

    def run(rooms: list[Room]) -> list[Room]:
        result = []
        for certified in (True, False):
            group = [rm for rm in rooms if (rm.display_name != outside) is certified]
            if group:
                inputs = [igh, str(certified), 1, 1, None, [], [], None, None, "20C", "25C", "20C", group]
                result += GHCompo_BuildingSegment(*inputs, _is_certified=certified).run()[0]
        return result

    return run


def _set_dwelling(units: int) -> Step:
    """The result of 'Set Dwelling' on all the Rooms."""

    def run(rooms: list[Room]) -> list[Room]:
        rooms, dwelling = [room.duplicate() for room in rooms], PhDwellings(units)
        for room in rooms:
            room.properties.energy.people = room.properties.energy.people.duplicate()
            room.properties.energy.people.properties.ph.dwellings = dwelling
        return rooms

    return run


def _appliance_component(igh, name: str) -> Step:
    def run(rooms: list[Room]) -> list[Room]:
        if name == "Set Residential Program":
            branches = GHCompo_CreatePHProgramSingleFamilyHome(igh, rooms).run().Branches
            return [room for branch in branches for room in branch]
        if name == "Add Process Equipment":
            return GHCompo_AddProcessEquip(igh, ["100-Phius defaults"], 2, 3, 1, rooms).run()
        return GHCompo_SetPhiusMFResidentialRoomLoads(igh, [], 3000.0, 1000.0, 0.0, 0.0, rooms).run()

    return run


def _export(steps: tuple[Step, ...]) -> dict[str, tuple[float, int]]:
    """The energy demand and quantity of each device in the PHX model, from the Rooms after all the steps."""
    rooms = [Room.from_box(name, 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i, name in enumerate(ROOMS)]
    for room in rooms:
        room.properties.energy.program_type = office_program
        room.properties.energy.people = room.properties.energy.people.duplicate()
        people_ph = room.properties.energy.people.properties.ph
        people_ph.number_bedrooms, people_ph.number_people = 1, 1
    for step in steps:
        rooms = step(rooms)

    hbjson = json.loads(json.dumps(Model("m", rooms).to_dict()))
    project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(hbjson))
    ((zone,),) = [variant.building.zones for variant in project.variants]
    return {
        type(device).__name__.replace("PhxDevice", ""): (device.get_energy_demand(), device.get_quantity())
        for device in zone.elec_equipment_collection
    }


@pytest.mark.parametrize("outside", [None] + ROOMS)
@pytest.mark.parametrize("component", ["Set Residential Program", "Add Process Equipment", "Set Phius MF Loads"])
def test_bldg_segment_can_come_before_or_after_the_appliances(fake_igh, component, outside):
    dwelling = _set_dwelling(1)
    segment, appliances = _bldg_segment(fake_igh, outside), _appliance_component(fake_igh, component)

    before, after = [_export((dwelling,) + order) for order in ((segment, appliances), (appliances, segment))]

    assert before == after
    assert {name: after[name][1] for name in APPLIANCES} == dict.fromkeys(APPLIANCES, 1)
    assert not [message for message in fake_igh.warnings if "Bldg Segment" in message or "Building Segment" in message]


def test_add_process_equipment_can_come_in_any_order(fake_igh):
    steps = [_set_dwelling(1), _bldg_segment(fake_igh, None), _appliance_component(fake_igh, "Add Process Equipment")]

    exports = [_export(order) for order in itertools.permutations(steps)]

    assert all(export == exports[0] for export in exports)
    assert {name: exports[0][name][1] for name in APPLIANCES} == dict.fromkeys(APPLIANCES, 1)


@pytest.mark.parametrize("units", [1, 2, 4, 7])
def test_the_multi_family_loads_keep_their_totals_for_any_number_of_units(fake_igh, units):
    export = _export(
        (_set_dwelling(units), _appliance_component(fake_igh, "Set Phius MF Loads"), _bldg_segment(fake_igh, None))
    )

    assert {name: export[name][1] for name in APPLIANCES} == dict.fromkeys(APPLIANCES, units)
    assert export["CustomMEL"] == (pytest.approx(3000), 1)
