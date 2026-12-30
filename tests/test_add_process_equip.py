# -*- coding: utf-8 -*-
"""'HBPH - Add Process Equipment' on several HB-Rooms of one dwelling.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/228
"""

from __future__ import annotations

import pytest
from honeybee.room import Room
from honeybee_energy.lib.programtypes import office_program
from honeybee_energy_ph.properties.load.people import PhDwellings
from honeybee_ph.bldg_segment import BldgSegment

from honeybee_ph_rhino.gh_compo_io.program.add_process_equip import GHCompo_AddProcessEquip


def _rooms(*dwellings: PhDwellings | None) -> list[Room]:
    """One Room for each value: Room_0, Room_1, ..."""
    rooms = []
    for i, dwelling in enumerate(dwellings):
        room = Room.from_box("Room_{}".format(i), 4, 4, 3)
        room.properties.energy.program_type = office_program
        if dwelling:
            room.properties.energy.people = room.properties.energy.people.duplicate()
            room.properties.energy.people.properties.ph.dwellings = dwelling
        rooms.append(room)
    return rooms


def _loads(igh, rooms: list[Room]) -> list[list[tuple[str, int, float]]]:
    """The type, quantity and annual energy [kWh] of the equipment in each Room."""
    rooms = GHCompo_AddProcessEquip(igh, ["1-dishwasher", "7-cooktop"], 2, 3, 1, rooms).run()
    return [
        [
            (
                load.display_name,
                load.properties.ph.ph_equipment.quantity,
                load.watts * sum(load.schedule.values()) / 1000,
            )
            for load in room.properties.energy.process_loads
        ]
        for room in rooms
    ]


ALL_EQUIPMENT = [("PhDishwasher", 1, pytest.approx(269)), ("PhCooktop", 1, pytest.approx(300))]


def test_several_rooms_of_one_dwelling_give_one_warning_that_names_them(fake_igh):
    dwelling = PhDwellings(1)

    assert _loads(fake_igh, _rooms(dwelling, PhDwellings(1), dwelling)) == [ALL_EQUIPMENT] * 3

    (message,) = fake_igh.warnings
    assert "'Room_0', 'Room_2' belong to the same dwelling, with 1 dwelling unit(s)" in message
    assert "count it 2 times" in message


@pytest.mark.parametrize("dwellings", [(PhDwellings(1), PhDwellings(1)), (None, None)], ids=["one each", "none"])
def test_rooms_that_do_not_share_a_dwelling_give_no_warning(fake_igh, dwellings):
    assert _loads(fake_igh, _rooms(*dwellings)) == [ALL_EQUIPMENT] * 2
    assert fake_igh.warnings == []


@pytest.mark.parametrize("count, warnings", [(2, 0), (3, 1)])
def test_a_dwelling_with_two_units_can_have_the_equipment_in_two_rooms(fake_igh, count, warnings):
    _loads(fake_igh, _rooms(*[PhDwellings(2)] * count))

    assert len(fake_igh.warnings) == warnings
    assert all("connect only 2 of these" in message for message in fake_igh.warnings)


def test_a_room_outside_the_certified_segment_is_not_counted(fake_igh):
    rooms = _rooms(*[PhDwellings(1)] * 2)
    basement = BldgSegment()
    basement.is_certified = False
    rooms[0].properties.ph.ph_bldg_segment = basement

    _loads(fake_igh, rooms)

    assert fake_igh.warnings == []
