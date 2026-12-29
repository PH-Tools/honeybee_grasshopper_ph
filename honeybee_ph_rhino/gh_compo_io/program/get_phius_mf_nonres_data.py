# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Get Phius Multi-Family Non-Residential Room Load Data."""

try:
    from typing import Any
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee.room import Room
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_energy.properties.room import RoomEnergyProperties
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_energy:\n\t{}".format(e))

try:
    from honeybee_ph.properties.room import RoomPhProperties
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_energy_ph.load import phius_mf
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_energy_ph:\n\t{}".format(e))

try:
    from ph_gh_component_io import gh_io
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from honeybee_ph_rhino.gh_compo_io.program._get_room_data import get_rooms_without_spaces, room_is_dwelling
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))


# -----------------------------------------------------------------------------


def check_for_rooms_without_spaces(_hb_rooms, _IGH):
    # type: (list[Room], gh_io.IGH) -> None
    """Warn about the Honeybee-Rooms with no PH-Spaces, which are not in the totals."""
    names = [rm.display_name for rm in get_rooms_without_spaces(_hb_rooms)]
    if not names:
        return

    msg = (
        "Warning: There are no PH-Spaces assigned to room: '{}'. A room without PH-Spaces is not included "
        "in the totals. That is correct for a shaft, an attic, or a similar room. If the room should be "
        "included, use the HB-PH 'Create Spaces' and 'Add Spaces' components to add Spaces to it "
        "first.".format("', '".join(names))
    )
    print(msg)
    _IGH.warning(msg)


def get_missing_load_names(_hb_room):
    # type: (Room) -> list[str]
    """Return the names of the loads in the calculation which the Honeybee-Room does not have."""
    room_prop_energy = getattr(_hb_room.properties, "energy")  # type: RoomEnergyProperties
    loads = [
        ("Lighting", room_prop_energy.lighting),
        ("Electric Equipment", room_prop_energy.electric_equipment),
    ]
    return [name for name, load in loads if load is None]


def check_for_rooms_without_loads(_hb_rooms, _IGH):
    # type: (list[Room], gh_io.IGH) -> None
    """Warn about the Honeybee-Rooms with PH-Spaces, but no Lighting or Electric Equipment load."""
    names = []
    for hb_room in _hb_rooms:
        missing = get_missing_load_names(hb_room)
        if missing and getattr(hb_room.properties, "ph").spaces:
            names.append("'{}' ({})".format(hb_room.display_name, ", ".join(missing)))
    if not names:
        return

    msg = (
        "Warning: These rooms do not have all the loads. The missing loads are: {}. A missing load counts as 0 "
        "in the totals. That is correct for a shaft, an attic, or a similar room. Check that each of these "
        "rooms has the right program.".format(", ".join(names))
    )
    print(msg)
    _IGH.warning(msg)


def get_PhiusNonResRooms(_hb_rooms, _area_unit):
    # type: (list[Room], str) -> list[phius_mf.PhiusNonResRoom]
    """Returns a list of PhiusNonResRoom objects."""

    non_res_spaces = []
    for i, hb_room in enumerate(_hb_rooms):
        try:
            room_prop_ph = getattr(hb_room.properties, "ph")  # type: RoomPhProperties
            for space in room_prop_ph.spaces:
                new_nonres_space = phius_mf.PhiusNonResRoom.from_ph_space(space, _area_unit)
                non_res_spaces.append(new_nonres_space)
        except Exception as e:
            msg = "Failed to get Phius-Non-Res data from Honeybee-Room [{}] '{}':\n\t{}".format(
                i, hb_room.display_name, e
            )
            print(msg)
            raise Exception(msg)

    return non_res_spaces


def get_mf_calc_program_data(_phius_non_res_rooms):
    # type: (list[phius_mf.PhiusNonResRoom]) -> list[str]
    """Return the Phius Non-Res-Space program data, formatted to match the Phius Multifamily Calc."""

    prog_collection = phius_mf.PhiusNonResProgramCollection()
    for phius_non_res_room in _phius_non_res_rooms:
        prog_collection.add_program(phius_non_res_room.program_type)

    return prog_collection.to_phius_mf_workbook()


def get_mf_calc_room_data_as_string(non_res_spaces):
    # type: (list[phius_mf.PhiusNonResRoom]) -> tuple[list[str], list[str]]
    """Return the Phius Non-Res-Space electrical energy, by room, formatted to match the Phius Multifamily Calc."""

    non_res_room_data_ = [sp.to_phius_mf_workbook() for sp in sorted(non_res_spaces, key=lambda x: x.name)]
    non_res_totals_ = [sp.to_phius_mf_workbook_results() for sp in sorted(non_res_spaces, key=lambda x: x.name)]

    HEADER = "Lighting Power Density (W/sf), Usage (days/year), Daily Usage (hrs/day), MELCOMM (kWh/yr.sf), LIGHTCOMM (kWh/yr), MELCOMM (kWh/yr)"
    non_res_totals_.insert(0, HEADER)

    return non_res_room_data_, non_res_totals_


def get_total_energy_consumption(non_res_spaces):
    # type: (list[phius_mf.PhiusNonResRoom]) -> tuple[float, float]
    """Return the total annual energy consumption for the Non-Res. HB-Rooms."""

    total_mel_ = sum(sp.mel_kWh_yr for sp in non_res_spaces)
    total_lighting_ = sum(sp.total_lighting_kWh for sp in non_res_spaces)

    return total_mel_, total_lighting_


# -----------------------------------------------------------------------------
# -- Component Interface


class GHCompo_GetPhiusMFNonResidentialLoadData(object):
    def __init__(self, _IGH, _hb_rooms, *args, **kwargs):
        # type: (gh_io.IGH, list[Room], *Any, **Any) -> None
        self.IGH = _IGH
        self.hb_rooms = _hb_rooms

    def run(self):
        # type: () -> tuple[list[str], list[str], list[str], float, float, list[Room]]
        if not self.hb_rooms:
            return [], [], [], 0, 0, []

        # ---------------------------------------------------------------------
        # -- Break out the Non-Res. HB-Rooms, Create Non-Res. Spaces
        hb_nonres_rooms = [rm for rm in self.hb_rooms if not room_is_dwelling(rm)]
        check_for_rooms_without_spaces(hb_nonres_rooms, self.IGH)
        check_for_rooms_without_loads(hb_nonres_rooms, self.IGH)
        phius_non_res_rooms = get_PhiusNonResRooms(hb_nonres_rooms, self.IGH.get_rhino_areas_unit_name())

        # ---------------------------------------------------------------------
        program_data = get_mf_calc_program_data(phius_non_res_rooms)
        room_data = get_mf_calc_room_data_as_string(phius_non_res_rooms)
        total_energy_consumption = get_total_energy_consumption(phius_non_res_rooms)

        return (program_data,) + room_data + total_energy_consumption + (hb_nonres_rooms,)
