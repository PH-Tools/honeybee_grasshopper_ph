# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""Utility functions for getting room data from the Honeybee-Rooms."""

from math import fsum

try:
    from honeybee.room import Room
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_energy.properties.room import RoomEnergyProperties
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_energy:\n\t{}".format(e))

try:
    from honeybee_energy_ph.dwellings import get_dwelling_obj, total_dwelling_count
    from honeybee_energy_ph.properties.load.people import PeoplePhProperties
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_energy_ph:\n\t{}".format(e))

try:
    from ph_gh_component_io import gh_io
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from ph_units.converter import convert
except ImportError as e:
    raise ImportError("\nFailed to import ph_units:\n\t{}".format(e))


def room_is_dwelling(_hb_room):
    # type: (Room) -> bool
    """Return True if the HB-Room is a 'dwelling' (residential).

    A Room without a 'People' load, such as a corridor, is not a dwelling: 'HBPH - Set Dwelling'
    adds a 'People' load to every Room it is used on.
    """
    return get_dwelling_obj(_hb_room) is not None


def get_rooms_without_spaces(_hb_rooms):
    # type: (list[Room]) -> list[Room]
    """Return the HB-Rooms which do not have any PH-Spaces."""
    return [rm for rm in _hb_rooms if len(rm.properties.ph.spaces) == 0]  # type: ignore


def get_num_dwellings(_hb_rooms):
    # type: (list[Room]) -> int
    """Return the total number of dwellings in the list of HB-Rooms. A Room without 'People' has none."""
    return total_dwelling_count(_hb_rooms)


def get_room_for_ph_equipment(_hb_rooms):
    # type: (list[Room]) -> Room
    """Return the one HB-Room of a dwelling that gets its PH-Equipment.

    PHX adds up the quantity of the same equipment in several HB-Rooms, so each copy is one more appliance. It does
    not export the HB-Rooms of a non-certified Building Segment, so use one of those only if there is no other.
    """
    for hb_room in _hb_rooms:
        if hb_room.properties.ph.ph_bldg_segment.is_certified:  # type: ignore
            return hb_room
    return _hb_rooms[0]


def get_room_floor_area_ft2(_hb_room, _IGH):
    # type: (Room, gh_io.IGH) -> float
    """Get the floor area of the room in ft2."""

    return convert(_hb_room.floor_area, _IGH.get_rhino_areas_unit_name(), "FT2") or 0.0


def get_avg_occupancy_rate(_hb_room):
    # type: (Room) -> float
    """Return the annual average of the occupancy schedule of an HB-Room that has a 'People' load.

    Do not read '.values' here: it is a method on a ScheduleRuleset, but a property on a ScheduleFixedInterval,
    which can also cover only a part of the year.
    """
    # -- Import here: every component imports this module, and must still load with an older honeybee-ph
    try:
        from honeybee_ph_utils.schedule_values import annual_schedule_values
    except ImportError as e:
        raise ImportError("\nPlease update honeybee-ph to version 2.0.16 or later:\n\t{}".format(e))

    hbe_prop = getattr(_hb_room.properties, "energy")  # type: RoomEnergyProperties
    values = annual_schedule_values(hbe_prop.people.occupancy_schedule)
    return fsum(values) / len(values)


def get_num_occupants(_hb_room):
    # type: (Room) -> float
    """Return the PH-Style number of people of the HB-Room, or 0 if it has no 'People' load."""
    hbe_prop = getattr(_hb_room.properties, "energy")  # type: RoomEnergyProperties
    if not hbe_prop.people:
        return 0

    hbph_ppl_prop = getattr(hbe_prop.people.properties, "ph")  # type: PeoplePhProperties
    return float(hbph_ppl_prop.number_people)


def get_num_bedrooms(hb_room):
    # type: (Room) -> int
    hbe_prop = getattr(hb_room.properties, "energy")  # type: RoomEnergyProperties
    if not hbe_prop.people:
        return 0

    hbph_ppl_prop = getattr(hbe_prop.people.properties, "ph")  # type: PeoplePhProperties
    return hbph_ppl_prop.number_bedrooms
