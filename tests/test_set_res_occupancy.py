# -*- coding: utf-8 -*-
"""'HBPH - Set Res Occupancy' with fewer values than HB Rooms, and with Rooms that cannot hold people.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/73
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/214
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/216
"""

from __future__ import annotations

import pytest
from honeybee.facetype import face_types
from honeybee.room import Room
from honeybee_energy.lib.programtypes import office_program
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.properties.load.people import PhDwellings

from honeybee_ph_rhino.gh_compo_io.program.get_res_occupancy import GHCompo_GetResOccupancy
from honeybee_ph_rhino.gh_compo_io.program.set_res_occupancy import GHCompo_SetResOccupancy

PROPERTIES = ["number_bedrooms", "number_people"]


def _room(name: str, occupancy: float = 0.5) -> Room:
    """A Room of 16 m2 with a constant occupancy schedule."""
    room = Room.from_box(name, 4, 4, 3)
    room.properties.energy.program_type = office_program
    people = room.properties.energy.people.duplicate()
    people.unlock()
    people.occupancy_schedule = ScheduleRuleset.from_constant_value("Occupancy_{}".format(occupancy), occupancy)
    room.properties.energy.people = people
    return room


def _rooms(count: int = 6) -> list[Room]:
    return [_room("Room_{}".format(i)) for i in range(count)]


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


def _room_without_floors() -> Room:
    room = _room("Void")
    for face in room.faces:
        if face.type == face_types.floor:
            face.type = face_types.air_boundary
    return room


def _room_never_occupied() -> Room:
    return _room("Closed", occupancy=0)


@pytest.mark.parametrize("make_room", [_room_without_floors, _room_never_occupied])
def test_a_room_with_zero_people_needs_no_floor_area_or_schedule(fake_igh, make_room):
    rooms = GHCompo_SetResOccupancy(fake_igh, [2, 0], [3, 0], False, _rooms(1) + [make_room()]).run()

    densities = [room.properties.energy.people.people_per_area for room in rooms]
    assert densities == pytest.approx([3 / 0.5 / 16, 0])


def test_the_rooms_of_a_dwelling_share_its_people_over_its_floor_area(fake_igh):
    rooms = _rooms(2)
    dwelling = PhDwellings(1)
    for room in rooms:
        room.properties.energy.people.properties.ph.dwellings = dwelling

    rooms = GHCompo_SetResOccupancy(fake_igh, [2, 0], [3, 0], False, rooms).run()

    densities = [room.properties.energy.people.people_per_area for room in rooms]
    assert densities == pytest.approx([3 / 0.5 / 32, 3 / 0.5 / 32])


@pytest.mark.parametrize(
    "make_room, message",
    [
        (_room_without_floors, "'Void' has no floor area"),
        (_room_never_occupied, "schedule of Room 'Closed' is always zero"),
    ],
)
def test_people_in_a_room_that_cannot_hold_them_name_the_room(fake_igh, make_room, message):
    component = GHCompo_SetResOccupancy(fake_igh, [2, 1], [3, 1], False, _rooms(1) + [make_room()])

    with pytest.raises(ValueError, match=message):
        component.run()


def test_get_occupancy_takes_the_rooms_from_set_res_occupancy_without_floors(fake_igh):
    rooms = GHCompo_SetResOccupancy(fake_igh, [2, 0], [3, 0], None, _rooms(1) + [_room_without_floors()]).run()

    assert GHCompo_GetResOccupancy(fake_igh, rooms).run() == (2, 3, 0)


def test_get_occupancy_reads_the_people_stored_on_a_room_without_floors(fake_igh):
    room = _room_without_floors()
    people_ph = room.properties.energy.people.properties.ph
    people_ph.number_bedrooms, people_ph.number_people, people_ph.dwellings = 1, 2, PhDwellings(1)

    assert GHCompo_GetResOccupancy(fake_igh, [room]).run() == (1, 2, 1)
