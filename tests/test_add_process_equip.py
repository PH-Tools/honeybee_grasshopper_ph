# -*- coding: utf-8 -*-
"""'HBPH - Add Process Equipment' on several HB-Rooms of one dwelling.

https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/228
"""

from __future__ import annotations

import pytest
from honeybee.room import Room
from honeybee_energy.lib.programtypes import office_program
from honeybee_energy_ph.properties.load.people import PhDwellings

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


def _loads(igh, rooms: list[Room]) -> list[int]:
    rooms = GHCompo_AddProcessEquip(igh, ["1-dishwasher", "7-cooktop"], 2, 3, 1, rooms).run()
    return [len(room.properties.energy.process_loads) for room in rooms]


def test_several_rooms_of_one_dwelling_give_one_warning_that_names_them(fake_igh):
    dwelling = PhDwellings(1)

    assert _loads(fake_igh, _rooms(dwelling, PhDwellings(1), dwelling)) == [2, 2, 2]

    (message,) = fake_igh.warnings
    assert "'Room_0', 'Room_2' are parts of ONE dwelling" in message
    assert "count each appliance 2 times" in message


@pytest.mark.parametrize("dwellings", [(PhDwellings(1), PhDwellings(1)), (None, None)], ids=["one each", "none"])
def test_rooms_that_do_not_share_a_dwelling_give_no_warning(fake_igh, dwellings):
    assert _loads(fake_igh, _rooms(*dwellings)) == [2, 2]
    assert fake_igh.warnings == []
