# -*- coding: utf-8 -*-
"""'HBPH - Set Res Occupancy' with fewer values than HB Rooms.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/73
"""

from __future__ import annotations

import pytest
from honeybee.room import Room
from honeybee_energy.lib.programtypes import office_program

from honeybee_ph_rhino.gh_compo_io.program.set_res_occupancy import GHCompo_SetResOccupancy

PROPERTIES = ["number_bedrooms", "number_people"]


def _rooms(count: int = 6) -> list[Room]:
    rooms = []
    for i in range(count):
        room = Room.from_box("Room_{}".format(i), 4, 4, 3)
        room.properties.energy.program_type = office_program
        rooms.append(room)
    return rooms


def _component(igh, values: list, rooms: list[Room]) -> GHCompo_SetResOccupancy:
    """The component with the same values on '_num_bedrooms' and '_num_people'."""
    return GHCompo_SetResOccupancy(igh, list(values), list(values), None, rooms)


@pytest.mark.parametrize("name", PROPERTIES)
@pytest.mark.parametrize(
    "values, expected",
    [
        ([2], [2, 2, 2, 2, 2, 2]),
        ([2, 1, 1], [2, 1, 1, 0, 0, 0]),
        ([1, 2, 3, 4, 5, 6], [1, 2, 3, 4, 5, 6]),
    ],
    ids=["one value goes to every room", "rooms without a value get zero", "one value for each room"],
)
def test_each_room_gets_a_value(fake_igh, name, values, expected):
    assert getattr(_component(fake_igh, values, _rooms()), name) == expected


@pytest.mark.parametrize("name", PROPERTIES)
@pytest.mark.parametrize("values", [[2], [2, 1, 1]])
def test_reading_the_values_does_not_change_the_input(fake_igh, name, values):
    bedrooms, people = list(values), list(values)
    component = GHCompo_SetResOccupancy(fake_igh, bedrooms, people, None, _rooms())

    assert getattr(component, name) == getattr(component, name)
    assert bedrooms == values
    assert people == values


def test_the_rooms_hold_only_the_occupants_and_bedrooms_entered(fake_igh):
    rooms = _component(fake_igh, [2, 1, 1], _rooms()).run()

    loads = [room.properties.energy.people for room in rooms]
    assert [load.properties.ph.number_people for load in loads] == [2, 1, 1, 0, 0, 0]
    assert [load.properties.ph.number_bedrooms for load in loads] == [2, 1, 1, 0, 0, 0]
    assert [load.people_per_area > 0 for load in loads] == [True, True, True, False, False, False]
