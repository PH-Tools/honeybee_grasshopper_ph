# -*- coding: utf-8 -*-
"""The Phius Multi-Family 'Get' components take HB Rooms without a 'People' load.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/190
"""

from __future__ import annotations

from honeybee.room import Room
from honeybee_energy.lib.programtypes import office_program
from honeybee_energy_ph.properties.load.people import PhDwellings
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.program.get_phius_mf_nonres_data import GHCompo_GetPhiusMFNonResidentialLoadData
from honeybee_ph_rhino.gh_compo_io.program.get_phius_mf_res_data import GHCompo_GetPhiusMFResidentialLoadData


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


def test_non_residential_counts_a_room_without_people(fake_igh):
    corridor = _room("Corridor", people=False)

    result = GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, _dwellings() + [corridor]).run()
    assert fake_igh.warnings + fake_igh.errors + fake_igh.remarks == []
    expected = GHCompo_GetPhiusMFNonResidentialLoadData(fake_igh, [_room("Corridor")]).run()

    assert result[-1] == [corridor]
    assert result[:-1] == expected[:-1]
    assert result[3] > 0 and result[4] > 0
