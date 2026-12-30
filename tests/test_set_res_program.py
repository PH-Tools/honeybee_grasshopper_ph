# -*- coding: utf-8 -*-
"""'HBPH - Set Residential Program' with zero people, a studio, and Rooms without PH-Style occupancy.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/218
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/216
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/217
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/222
"""

from __future__ import annotations

import pytest
from honeybee.facetype import face_types
from honeybee.room import Room
from honeybee_energy.lib.programtypes import office_program, plenum_program
from honeybee_energy.schedule.fixedinterval import ScheduleFixedInterval
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.properties.load.people import PhDwellings

from honeybee_ph_rhino.gh_compo_io.program.set_res_occupancy import GHCompo_SetResOccupancy
from honeybee_ph_rhino.gh_compo_io.program.set_res_program import (
    GHCompo_CreatePHProgramSingleFamilyHome,
    get_occupancy_values,
)


def _room(name: str, people: float = 2.0) -> Room:
    """A Room of 16 m2 with only a Honeybee-Energy load, for an average number of people."""
    room = Room.from_box(name, 4, 4, 3)
    room.properties.energy.program_type = office_program
    load = room.properties.energy.people.duplicate()
    load.unlock()
    load.people_per_area = people / 16
    load.occupancy_schedule = ScheduleRuleset.from_constant_value("Always", 1)
    room.properties.energy.people = load
    return room


def _set_occupancy(igh, bedrooms: list, people: list, dwelling: PhDwellings | None = None) -> list[Room]:
    """One Room for each value, from 'HBPH - Set Res Occupancy'."""
    rooms = [_room("Room_{}".format(i)) for i in range(len(people))]
    for room in rooms:
        if dwelling:
            room.properties.energy.people.properties.ph.dwellings = dwelling
    return GHCompo_SetResOccupancy(igh, bedrooms, people, None, rooms).run()


def test_rooms_with_zero_entered_get_no_bedroom_and_no_warning(fake_igh):
    rooms = [_room("Room_{}".format(i)) for i in range(6)]
    rooms = GHCompo_SetResOccupancy(fake_igh, [2, 1, 1], [2, 1, 1], None, rooms).run()

    values = [get_occupancy_values(fake_igh, [room]) for room in rooms]

    assert values == [(2, 2), (1, 1), (1, 1), (0, 0), (0, 0), (0, 0)]
    assert fake_igh.warnings == []


def test_bedrooms_entered_with_zero_people_are_kept(fake_igh):
    assert get_occupancy_values(fake_igh, _set_occupancy(fake_igh, [2], [0])) == (2, 0)


@pytest.mark.parametrize("people, bedrooms", [(3.0, 2.0), (1.0, 0.0), (0.4, 0.0)])
def test_a_room_with_only_a_honeybee_energy_load_uses_the_fallback(fake_igh, people, bedrooms):
    values = get_occupancy_values(fake_igh, [_room("Room", people)])

    assert values == pytest.approx((bedrooms, people))
    assert len(fake_igh.warnings) == 1
    assert "No PH-Style Occupancy information found" in fake_igh.warnings[0]


def test_the_fallback_uses_the_average_of_a_fixed_interval_schedule(fake_igh):
    room = _room("Room", 6.0)
    room.properties.energy.people.unlock()
    room.properties.energy.people.occupancy_schedule = ScheduleFixedInterval("Half", [1, 0] * 4380)

    assert get_occupancy_values(fake_igh, [room]) == pytest.approx((2, 3))


def test_a_room_without_floors_adds_no_people_to_the_fallback(fake_igh):
    rooms = [_room("Room", 3.0), _room("Void", 3.0)]
    dwelling = PhDwellings(1)
    for room in rooms:
        room.properties.energy.people.properties.ph.dwellings = dwelling
    for face in rooms[1].faces:
        if face.type == face_types.floor:
            face.type = face_types.air_boundary

    (branch,) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, rooms).run().Branches

    assert [room.properties.energy.people.people_per_area for room in branch] == pytest.approx([3 / 16, 3 / 16])


def test_the_fallback_counts_one_person_without_a_bedroom_for_each_dwelling(fake_igh):
    room = _room("Two_Studios", 2.0)
    room.properties.energy.people.properties.ph.dwellings = PhDwellings(2)

    assert get_occupancy_values(fake_igh, [room]) == pytest.approx((0, 2))


def test_the_fallback_keeps_the_bedrooms_entered_in_another_room_of_the_dwelling(fake_igh):
    dwelling = PhDwellings(1)
    room_not_set = _room("Not_Set", 2.0)
    room_not_set.properties.energy.people.properties.ph.dwellings = dwelling

    rooms = _set_occupancy(fake_igh, [2], [0], dwelling) + [room_not_set]

    assert get_occupancy_values(fake_igh, rooms) == pytest.approx((2, 2))


def test_a_dwelling_with_zero_people_warns_that_a_studio_has_one(fake_igh):
    rooms = _set_occupancy(fake_igh, [0, 0], [0, 0], PhDwellings(1))

    assert get_occupancy_values(fake_igh, rooms) == (0, 0)
    assert len(fake_igh.warnings) == 1
    assert "'Room_0', 'Room_1' has zero people" in fake_igh.warnings[0]
    assert "a studio has 0 bedrooms and 1 person" in fake_igh.warnings[0]


def _hot_water_and_mel(room: Room) -> tuple[float, float]:
    """The hot water [gal/day] and the miscellaneous electric load [kWh/yr] of a Room of 16 m2."""
    energy = room.properties.energy
    (mel,) = [load for load in energy.process_loads if load.display_name == "PhPhiusMEL"]
    gallons = energy.service_hot_water.flow_per_area * 16 * 24 / 3.785412
    return gallons, mel.watts * sum(mel.schedule.values()) / 1000


# The hot water of 0 bedrooms, and 80% of (413 kWh/yr + 0.91 kWh/yr for each ft2)
LOADS_WITHOUT_BEDROOMS = pytest.approx((34.61, 0.8 * (413 + 0.91 * 172.2226)), rel=1e-4)


@pytest.mark.parametrize("dwelling", [None, PhDwellings(1)])
def test_a_studio_has_one_person_and_the_loads_of_a_dwelling(fake_igh, dwelling):
    rooms = _set_occupancy(fake_igh, [0], [1], dwelling)

    assert get_occupancy_values(fake_igh, rooms) == (0, 1)
    (branch,) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, rooms).run().Branches
    energy = branch[0].properties.energy
    assert fake_igh.warnings == []
    assert energy.people.people_per_area == pytest.approx(1 / 16)
    assert len(energy.process_loads) == 8
    assert _hot_water_and_mel(branch[0]) == LOADS_WITHOUT_BEDROOMS


@pytest.mark.parametrize("bedrooms, gallons", [(0, 34.61), (2, 57.67), (3, 69.20)])
def test_the_hot_water_agrees_with_the_building_america_protocols(fake_igh, bedrooms, gallons):
    """The sum of the end uses in Table 11 of https://docs.nlr.gov/docs/fy14osti/60988.pdf (#223)."""
    rooms = _set_occupancy(fake_igh, [bedrooms], [bedrooms + 1])

    (branch,) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, rooms).run().Branches

    assert _hot_water_and_mel(branch[0])[0] == pytest.approx(gallons, rel=1e-4)


def _loads(room: Room) -> tuple[float, float, float, int]:
    energy = room.properties.energy
    hot_water = energy.service_hot_water.flow_per_area if energy.service_hot_water else 0
    return energy.people.people_per_area, energy.lighting.watts_per_area, hot_water, len(energy.process_loads)


def _room_without_floors(igh) -> Room:
    (room,) = _set_occupancy(igh, [0], [0])
    for face in room.faces:
        if face.type == face_types.floor:
            face.type = face_types.air_boundary
    return room


@pytest.mark.parametrize("name", ["zero entered", "no floors", "no program"])
def test_a_room_without_a_dwelling_and_people_gets_no_dwelling_loads(fake_igh, name):
    """https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/221"""
    make_room = {
        "zero entered": lambda: _set_occupancy(fake_igh, [0], [0])[0],
        "no floors": lambda: _room_without_floors(fake_igh),
        "no program": lambda: Room.from_box("Crawlspace", 4, 4, 3),
    }
    room = make_room[name]()
    (home,) = _set_occupancy(fake_igh, [2], [3], PhDwellings(1))
    fake_igh.warnings.clear()

    (empty,), (home,) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, [room, home]).run().Branches

    assert _loads(empty) == (0, 0, 0, 0)
    assert empty.properties.energy.lighting.properties.ph.ph_equipment is None
    assert empty.properties.energy.setpoint.heating_setpoint == pytest.approx(20)
    assert _loads(home)[3] == 8 and all(_loads(home))
    (message,) = fake_igh.warnings
    assert "HB-Rooms: '{}' are not in a dwelling".format(room.display_name) in message


def test_an_empty_room_loses_its_hot_water_and_warns_about_its_process_loads(fake_igh):
    """A Room that an earlier run gave the loads of a dwelling."""
    ((room,),) = (
        GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, _set_occupancy(fake_igh, [2], [3], None)).run().Branches
    )
    (room,) = GHCompo_SetResOccupancy(fake_igh, [0], [0], None, [room]).run()
    hot_water = room.properties.energy.service_hot_water.flow_per_area
    assert hot_water > 0 and fake_igh.warnings == []

    ((empty,),) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, [room]).run().Branches

    assert _loads(empty) == (0, 0, 0, 8)
    assert room.properties.energy.service_hot_water.flow_per_area == hot_water
    kept, no_loads = fake_igh.warnings
    assert "HB-Room: Room_0 already has 8 Process Loads defined, and KEEPS them" in kept
    assert "'Room_0' are not in a dwelling" in no_loads


@pytest.mark.parametrize(
    "bedrooms, people, dwelling",
    [([2], [0], None), ([2, 0], [3, 0], PhDwellings(1))],
    ids=["bedrooms without people", "a room with zero people in a dwelling"],
)
def test_a_room_of_a_home_keeps_its_loads_with_zero_people(fake_igh, bedrooms, people, dwelling):
    rooms = _set_occupancy(fake_igh, bedrooms, people, dwelling)

    (branch,) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, rooms).run().Branches

    for room in branch:
        assert _loads(room)[1] > 0 and _loads(room)[2] > 0 and _loads(room)[3] == 8
    assert fake_igh.warnings == []


@pytest.mark.parametrize("units, warnings", [(1, 0), (2, 1)])
def test_a_room_with_several_dwelling_units_warns_that_it_gets_the_loads_of_one(fake_igh, units, warnings):
    rooms = _set_occupancy(fake_igh, [0], [units], PhDwellings(units))

    (branch,) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, rooms).run().Branches

    assert _hot_water_and_mel(branch[0]) == LOADS_WITHOUT_BEDROOMS
    assert len(fake_igh.warnings) == warnings
    assert all("'Room_0' hold 2 dwelling units" in warning for warning in fake_igh.warnings)


def test_a_room_without_loads_in_its_program_gets_the_same_loads_as_another_room(fake_igh):
    """https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/229"""
    rooms = [_room("Office", 3.0), _room("Plenum", 3.0)]
    people = rooms[1].properties.energy.people
    rooms[1].properties.energy.program_type = plenum_program
    rooms[1].properties.energy.people = people
    assert rooms[1].properties.energy.lighting is None

    (office,), (plenum,) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, rooms).run().Branches

    def values(room):
        energy = room.properties.energy
        return [
            energy.people.people_per_area,
            energy.lighting.watts_per_area,
            energy.electric_equipment.watts_per_area,
            energy.infiltration.flow_per_exterior_area,
            energy.ventilation.air_changes_per_hour,
            energy.setpoint.heating_setpoint,
            energy.setpoint.cooling_setpoint,
            energy.service_hot_water.flow_per_area,
        ]

    assert values(plenum) == values(office)


def test_a_room_without_people_in_its_program_gets_a_people_load_of_zero(fake_igh):
    room = Room.from_box("No_Program", 4, 4, 3)
    assert room.properties.energy.people is None

    ((room,),) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, [room]).run().Branches

    assert room.properties.energy.people.people_per_area == 0


def test_a_dwelling_without_floor_area_gives_an_error_that_names_its_rooms(fake_igh):
    rooms = _set_occupancy(fake_igh, [0, 0], [0, 0], PhDwellings(1))
    for room in rooms:
        for face in room.faces:
            if face.type == face_types.floor:
                face.type = face_types.air_boundary

    with pytest.raises(ValueError, match="'Room_0', 'Room_1' have no floor area"):
        GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, rooms).run()
