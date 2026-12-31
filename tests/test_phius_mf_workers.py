# -*- coding: utf-8 -*-
"""The Phius Multi-Family components with HB Rooms without a load ('People', 'Lighting', ...), or without PH-Spaces.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/190
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/192
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/194
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/196
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/211
https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/227
https://github.com/PH-Tools/honeybee_ph/issues/282
https://github.com/PH-Tools/honeybee_ph/issues/284
"""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.lib.programtypes import office_program
from honeybee_energy_ph.load.ph_equipment import PhDishwasher
from honeybee_energy_ph.properties.load.people import PhDwellings
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model

from honeybee_ph_rhino.gh_compo_io.program._get_room_data import get_num_dwellings
from honeybee_ph_rhino.gh_compo_io.program.get_phius_mf_nonres_data import GHCompo_GetPhiusMFNonResidentialLoadData
from honeybee_ph_rhino.gh_compo_io.program.get_phius_mf_res_data import GHCompo_GetPhiusMFResidentialLoadData
from honeybee_ph_rhino.gh_compo_io.program.set_phius_mf_nonres import GHCompo_SetPhiusMFNonResidentialRoomLoads
from honeybee_ph_rhino.gh_compo_io.program.set_phius_mf_res import GHCompo_SetPhiusMFResidentialRoomLoads


def _add_space(room: Room) -> None:
    segment = SpaceFloorSegment()
    segment.geometry = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 4, 0), Point3D(0, 4, 0)])
    volume = SpaceVolume()
    volume.floor = SpaceFloor()
    volume.floor.add_floor_segment(segment)
    volume.avg_ceiling_height = 3.0
    space = Space(room)
    space.name = room.display_name
    space.add_new_volumes(volume)
    room.properties.ph.add_new_space(space)


def _room(name: str, story: str = "1", people: bool = True, dwelling: bool = False, spaces: bool = True) -> Room:
    """An HB Room with lighting and electric equipment, like a corridor when 'people' is False."""
    room = Room.from_box(name, 4, 4, 3)
    room.story = story
    program = office_program.duplicate()
    if not people:
        program.people = None
    room.properties.energy.program_type = program
    if dwelling:
        room.properties.energy.people = room.properties.energy.people.duplicate()
        room.properties.energy.people.properties.ph.dwellings = PhDwellings(1)
    if spaces:
        _add_space(room)
    return room


def _dwellings(**kwargs) -> list[Room]:
    return [_room("Apt_1", "1", dwelling=True, **kwargs), _room("Apt_2", "2", dwelling=True, **kwargs)]


def test_residential_names_the_rooms_without_people_and_leaves_them_out(fake_igh):
    apartments = _dwellings()
    corridors = [_room("Corridor_1", people=False), _room("Corridor_2", people=False)]

    result = GHCompo_GetPhiusMFResidentialLoadData(fake_igh, apartments + corridors).run()

    (msg,) = fake_igh.warnings
    assert "no 'People' property" in msg and "'Corridor_1', 'Corridor_2'" in msg and "Apt_" not in msg
    assert fake_igh.errors == []
    assert result == GHCompo_GetPhiusMFResidentialLoadData(fake_igh, apartments).run()


def test_residential_names_a_room_without_people_when_no_room_is_a_dwelling(fake_igh):
    result = GHCompo_GetPhiusMFResidentialLoadData(fake_igh, [_room("Corridor_1", people=False)]).run()

    people_msg, no_rooms_msg = fake_igh.warnings  # -- No message about the stories: there is no room to sort
    assert "'People'" in people_msg and "'Corridor_1'" in people_msg
    assert "No Residential HB-Rooms" in no_rooms_msg
    assert result[2:] == (0, 0, 0, 0, [])


def test_residential_rooms_without_spaces_give_only_the_spaces_message(fake_igh):
    GHCompo_GetPhiusMFResidentialLoadData(fake_igh, _dwellings(spaces=False)).run()

    (msg,) = fake_igh.errors
    assert "no PH-Spaces assigned to room: 'Apt_1'" in msg
    assert fake_igh.warnings == []


@pytest.mark.parametrize("names", [["Apt_3"], ["Apt_3", "Apt_4"]])
def test_residential_stops_with_empty_outputs_when_a_dwelling_has_no_spaces(fake_igh, names):
    no_spaces = [_room(n, dwelling=True, spaces=False) for n in names]
    rooms = _dwellings() + no_spaces + [_room("Office", spaces=False)]

    result = GHCompo_GetPhiusMFResidentialLoadData(fake_igh, rooms).run()

    (msg,) = fake_igh.errors
    assert "no PH-Spaces assigned to room: '{}'.".format("', '".join(names)) in msg
    assert "Apt_1" not in msg and "Apt_2" not in msg and "Office" not in msg
    assert result == GHCompo_GetPhiusMFResidentialLoadData(fake_igh, []).run()


def test_residential_does_not_stop_on_a_non_residential_room_without_spaces(fake_igh):
    apartments = _dwellings()

    result = GHCompo_GetPhiusMFResidentialLoadData(fake_igh, apartments + [_room("Office", spaces=False)]).run()

    assert fake_igh.warnings + fake_igh.errors == []
    assert result == GHCompo_GetPhiusMFResidentialLoadData(fake_igh, apartments).run()
    assert result[2] > 0 and result[-1] == apartments


@pytest.mark.parametrize(
    "story, label", [("1, East", "1; East"), ("1, East, Rear", "1; East; Rear"), ("1 East", "1 East"), ("1", "001")]
)
def test_residential_story_name_stays_in_one_column(fake_igh, story, label):
    apartment = _room("Apt_1", story, dwelling=True)

    (row,) = GHCompo_GetPhiusMFResidentialLoadData(fake_igh, [apartment]).run()[0]

    name, floor_area, dwellings, bedrooms = row.split(",")
    assert name == label
    assert (float(floor_area), dwellings, bedrooms) == (pytest.approx(172.22, abs=0.01), "1", "0")
    assert apartment.story == story


@pytest.mark.parametrize("names", [["Shaft"], ["Shaft", "Attic"]])
def test_non_residential_names_the_rooms_without_spaces_and_does_not_stop(fake_igh, names):
    office = _room("Office")
    no_spaces = [_room(n, people=(n != "Attic"), spaces=False) for n in names]
    rooms = [office] + no_spaces + _dwellings(spaces=False)

    result = GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, rooms).run()

    (msg,) = fake_igh.warnings
    assert "no PH-Spaces assigned to room: '{}'.".format("', '".join(names)) in msg
    assert "Office" not in msg and "Apt_" not in msg
    assert fake_igh.errors == []
    assert result[-1] == [office] + no_spaces
    assert result[:-1] == GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, [office]).run()[:-1]
    assert result[3] > 0 and result[4] > 0


def test_non_residential_gives_no_warning_when_only_a_dwelling_has_no_spaces(fake_igh):
    GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, [_room("Office")] + _dwellings(spaces=False)).run()

    assert fake_igh.warnings + fake_igh.errors + fake_igh.remarks == []


def _room_without(name: str, *loads: str, **kwargs) -> Room:
    """An HB Room with a program that does not have the loads, like a shaft."""
    room = _room(name, **kwargs)
    program = room.properties.energy.program_type.duplicate()
    program.identifier = name
    for load in loads:
        setattr(program, load, None)
    room.properties.energy.program_type = program
    return room


def test_non_residential_names_the_rooms_with_a_missing_load_and_counts_it_as_0(fake_igh):
    office = _room("Office")
    rooms = [
        office,
        _room_without("Attic", "lighting"),
        _room_without("Lobby", "electric_equipment"),
        _room_without("Shaft", "lighting", "electric_equipment"),
    ]
    _, _, _, office_mel, office_lighting, _ = GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, [office]).run()
    assert fake_igh.warnings == []

    result = GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, rooms).run()

    (msg,) = fake_igh.warnings
    assert "'Attic' (Lighting), 'Lobby' (Electric Equipment), 'Shaft' (Lighting, Electric Equipment)." in msg
    assert "counts as 0" in msg and "right program" in msg and "Office" not in msg
    assert fake_igh.errors == []
    assert office_mel > 0 and office_lighting > 0
    assert result[3:] == (pytest.approx(2 * office_mel), pytest.approx(2 * office_lighting), rooms)
    # -- The shaft adds 0 to the totals, but still has its rows for the calculator
    assert [row.split(",")[3] for row in result[1]] == ["-Attic", "-Lobby", "-Office", "-Shaft"]
    assert [float(value) for value in result[2][-1].split(",")] == [0, 365, 0, 0, 0, 0]


def _lighting_by_room(result) -> dict[str, tuple[float, float]]:
    """The lighting power (W/ft2) of each room: from the program row with its program name, and from the totals."""
    program_data, room_data, totals = result[:3]
    lighting = {row.split(",")[0]: float(row.split(",")[3]) for row in program_data}
    assert len(lighting) == len(program_data)  # -- No two program rows with the same name
    rooms = [row.split(",") for row in room_data]
    return {
        room[3]: (lighting[room[0]], float(total.split(",")[0])) for room, total in zip(rooms, totals[1:], strict=True)
    }


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("lighting_a", ["program", "missing"])
def test_non_residential_rooms_with_one_program_and_different_loads_get_their_own_program_row(
    fake_igh, lighting_a, reverse
):
    room_a = _room("A") if lighting_a == "program" else _room_without("A", "lighting")
    room_b = _room("B")
    room_b.properties.energy.program_type = room_a.properties.energy.program_type
    lighting = office_program.lighting.duplicate()
    lighting.watts_per_area *= 2
    room_b.properties.energy.lighting = lighting
    rooms = [room_b, room_a] if reverse else [room_a, room_b]

    result = GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, rooms).run()

    office = office_program.lighting.watts_per_area * 0.09290304  # -- W/ft2
    expected_a = office if lighting_a == "program" else 0
    assert len(result[0]) == 2
    assert _lighting_by_room(result) == {
        "-A": pytest.approx((expected_a, expected_a)),
        "-B": pytest.approx((2 * office, 2 * office)),
    }


def test_non_residential_rooms_with_one_program_and_the_same_loads_share_one_program_row(fake_igh):
    result = GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, [_room("A"), _room("B")]).run()

    (program_row,) = result[0]
    assert [program_row.split(",")[0]] + [row.split(",")[0] for row in result[1]] == [office_program.display_name] * 3


def test_non_residential_names_a_room_without_spaces_and_loads_only_in_the_spaces_message(fake_igh):
    dwelling = _room_without("Apt_1", "lighting", dwelling=True)
    shaft = _room_without("Shaft", "lighting", "electric_equipment", spaces=False)

    GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, [_room("Office"), dwelling, shaft]).run()

    (msg,) = fake_igh.warnings
    assert "no PH-Spaces assigned to room: 'Shaft'." in msg


def test_non_residential_counts_a_room_without_people(fake_igh):
    corridor = _room("Corridor", people=False)

    result = GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, _dwellings() + [corridor]).run()
    assert fake_igh.warnings + fake_igh.errors + fake_igh.remarks == []
    expected = GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, [_room("Corridor")]).run()

    assert result[-1] == [corridor]
    assert result[:-1] == expected[:-1]
    assert result[3] > 0 and result[4] > 0


def test_set_non_residential_loads_on_a_room_without_people(fake_igh):
    corridor = _room("Corridor", people=False)

    (room,) = GHCompo_SetPhiusMFNonResidentialRoomLoads(fake_igh, [], 100.0, 50.0, [corridor]).run()

    equipment = [load.properties.ph.ph_equipment for load in room.properties.energy.process_loads]
    assert sorted((e.comment, e.energy_demand) for e in equipment) == [("LIGHTS_Int_Comm", 50.0), ("MEL_Comm", 100.0)]
    assert room.properties.energy.people is None


def test_set_residential_loads_stops_on_a_room_without_people(fake_igh):
    """The corridor would take a share of the loads of the apartments."""
    rooms = _dwellings() + [_room("Corridor", people=False)]

    with pytest.raises(ValueError, match="no 'People' property assigned to room: 'Corridor'"):
        GHCompo_SetPhiusMFResidentialRoomLoads(fake_igh, [], 100.0, 50.0, 0.0, 0.0, rooms).run()


def test_set_residential_loads_names_the_rooms_that_are_not_dwellings(fake_igh):
    rooms = _dwellings() + [_room("Office"), _room("Lobby")]

    result = GHCompo_SetPhiusMFResidentialRoomLoads(fake_igh, [], 100.0, 50.0, 0.0, 0.0, rooms).run()

    (msg,) = fake_igh.warnings
    assert "not a dwelling: 'Office', 'Lobby'." in msg and "'Set Dwelling'" in msg and "Apt_" not in msg
    assert fake_igh.errors == []
    # -- Every room still gets its share of the loads
    assert [room.display_name for room in result] == ["Apt_1", "Apt_2", "Office", "Lobby"]
    for room in result:
        equipment = [load.properties.ph.ph_equipment for load in room.properties.energy.process_loads]
        assert len(equipment) == 9
        assert [e.energy_demand for e in equipment[5:7]] == [25.0, 12.5]


def test_set_residential_loads_does_not_stop_when_no_room_is_a_dwelling(fake_igh):
    """A file in which 'Set Dwelling' was never used gets the same loads as before the warning."""
    rooms = GHCompo_SetPhiusMFResidentialRoomLoads(
        fake_igh, [], 100.0, 50.0, 0.0, 0.0, [_room("Apt_1"), _room("Apt_2")]
    ).run()

    (msg,) = fake_igh.warnings
    assert "'Apt_1', 'Apt_2'" in msg
    assert [room.display_name for room in rooms] == ["Apt_1", "Apt_2"]
    for room in rooms:
        equipment = [load.properties.ph.ph_equipment for load in room.properties.energy.process_loads]
        assert sorted(type(e).__name__ for e in equipment[:5]) == [
            "PhClothesDryer",
            "PhClothesWasher",
            "PhCooktop",
            "PhDishwasher",
            "PhFridgeFreezer",
        ]
        assert [(e.comment, e.energy_demand) for e in equipment[5:]] == [
            ("MEL_Dwelling", 50.0),
            ("LIGHTS_Int_Dwelling", 25.0),
            ("LIGHTS_Ext_Dwelling", 0.0),
            ("LIGHTS_Garage", 0.0),
        ]


APPLIANCES = ["PhClothesDryer", "PhClothesWasher", "PhCooktop", "PhDishwasher", "PhFridgeFreezer"]


def _apartments(count: int, rooms_each: int, units: int = 1) -> list[Room]:
    """Apartments with 1 bedroom and 2 people in each unit, entered in the first Room."""
    rooms = []
    for i in range(count):
        dwelling = PhDwellings(units)
        for j in range(rooms_each):
            room = _room("Apt_{}_{}".format(i, j), dwelling=True)
            people_ph = room.properties.energy.people.properties.ph
            people_ph.dwellings = dwelling
            if j == 0:
                people_ph.number_bedrooms, people_ph.number_people = units, 2 * units
            rooms.append(room)
    return rooms


@pytest.mark.parametrize("count, rooms_each, units", [(1, 1, 1), (3, 1, 1), (1, 3, 1), (3, 2, 1), (1, 1, 4), (2, 2, 3)])
def test_set_residential_loads_gives_each_dwelling_unit_one_set_of_appliances(fake_igh, count, rooms_each, units):
    """The quantity and the EnergyPlus loads: https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/227"""
    rooms = GHCompo_SetPhiusMFResidentialRoomLoads(
        fake_igh, [], 3000.0, 1000.0, 300.0, 0.0, _apartments(count, rooms_each, units)
    ).run()

    # -- kWh/yr of each load in one Room, for equal Rooms
    share = units / rooms_each
    expected = {
        "PhDishwasher": 269 * share,
        "PhClothesWasher": 120 * share,
        "PhFridgeFreezer": 445.3 * share,
        "PhCooktop": 200 * share,
        "PhClothesDryer": 270.43 * share,
        "PhCustomAnnualMEL": 3000 / len(rooms),
        "PhCustomAnnualLighting": 1300 / len(rooms),
    }
    for room in rooms:
        kwh, quantity = {}, {}
        for load in room.properties.energy.process_loads:
            name = load.display_name
            kwh[name] = kwh.get(name, 0) + load.watts * sum(load.schedule.values()) / 1000
            if not name.startswith("PhCustom"):
                quantity[name] = load.properties.ph.ph_equipment.quantity

        assert kwh == pytest.approx(expected, rel=1e-4)
        assert quantity == dict.fromkeys(APPLIANCES, units)


@pytest.mark.parametrize(
    "quantity, per_unit",
    [("2", 2), ("2.0", 2), (2, 2), (0, 1), ("0", 1), (" ", 1), (None, 1), ("None", 1)],
)
def test_set_residential_loads_preserves_one_aggregate_appliance_count_in_hbjson(fake_igh, quantity, per_unit):
    """Legacy text counts use the same per-unit kWh as a numeric input and scale once across three units."""
    dishwasher = PhDishwasher.phius_default()
    dishwasher.quantity = quantity
    numeric = PhDishwasher.phius_default()
    numeric.quantity = per_unit
    apartment, segment = _apartments(1, 2, units=3), BldgSegment()
    for room in apartment:
        room.properties.ph.ph_bldg_segment = segment
    rooms = GHCompo_SetPhiusMFResidentialRoomLoads(fake_igh, [dishwasher], 0.0, 0.0, 0.0, 0.0, apartment).run()

    assert dishwasher.quantity == quantity
    hbjson = json.loads(json.dumps(Model("m", rooms).to_dict()))
    restored = Model.from_dict(hbjson)
    assert len(restored.rooms) == 2
    counts = []
    for room in restored.rooms:
        (load,) = [p for p in room.properties.energy.process_loads if p.display_name == "PhDishwasher"]
        assert load.watts * sum(load.schedule.values()) / 1000 == pytest.approx(numeric.annual_energy_kWh() * 3 / 2)
        counts.append(load.properties.ph.ph_equipment.quantity)
    assert counts == [per_unit * 3] * 2

    ((zone,),) = [variant.building.zones for variant in convert_hb_model_to_PhxProject(restored).variants]
    assert [
        device.get_quantity()
        for device in zone.elec_equipment_collection
        if type(device).__name__ == "PhxDeviceDishwasher"
    ] == [per_unit * 3]


def test_set_residential_loads_exports_the_appliances_of_each_dwelling_from_a_certified_room(fake_igh):
    """Two apartments, each with a first Room outside the certified segment."""
    basement, building = BldgSegment(), BldgSegment()
    basement.is_certified = False
    rooms = _apartments(2, 3)
    for i, room in enumerate(rooms):
        room.move(Vector3D(i * 10, 0, 0))
        room.properties.ph.ph_bldg_segment = building if i % 3 else basement

    rooms = GHCompo_SetPhiusMFResidentialRoomLoads(fake_igh, [], 100.0, 50.0, 0.0, 0.0, rooms).run()

    hbjson = json.loads(json.dumps(Model("m", rooms).to_dict()))
    project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(hbjson))
    ((zone,),) = [variant.building.zones for variant in project.variants]
    names = [type(device).__name__.replace("PhxDevice", "Ph") for device in zone.elec_equipment_collection]
    quantities = [device.get_quantity() for device in zone.elec_equipment_collection]
    assert sorted((n, q) for n, q in zip(names, quantities) if "Custom" not in n) == [(n, 2) for n in APPLIANCES]


def test_set_residential_loads_gives_no_warning_when_all_rooms_are_dwellings(fake_igh):
    GHCompo_SetPhiusMFResidentialRoomLoads(fake_igh, [], 100.0, 50.0, 0.0, 0.0, _dwellings()).run()

    assert fake_igh.warnings + fake_igh.errors == []


def test_each_dwelling_is_counted_once_and_a_room_without_people_is_not_counted():
    one_room, bedroom, living = [_room(n, dwelling=True) for n in ("Apt_1", "Apt_2_Bed", "Apt_2_Living")]
    living.properties.energy.people.properties.ph.dwellings = bedroom.properties.energy.people.properties.ph.dwellings
    three_units = _room("Apts_3_to_5", dwelling=True)
    three_units.properties.energy.people.properties.ph.dwellings = PhDwellings(3)
    rooms = [one_room, bedroom, living, three_units, _room("Office")]

    assert get_num_dwellings(rooms) == 5
    assert get_num_dwellings(rooms + [_room("Corridor", people=False)]) == 5
