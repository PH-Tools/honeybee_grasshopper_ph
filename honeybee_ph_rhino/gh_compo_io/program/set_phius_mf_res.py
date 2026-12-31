# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Set Phius Multi-Family Residential Room Loads."""

import os

try:
    from typing import Any
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee.config import folders
    from honeybee.room import Room
    from honeybee.typing import clean_and_id_ep_string
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_energy.load.process import Process
    from honeybee_energy.properties.room import RoomEnergyProperties
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_energy_ph.dwellings import group_rooms_by_dwelling
    from honeybee_energy_ph.load import ph_equipment
    from honeybee_energy_ph.properties.load.process import ProcessPhProperties
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_energy_ph:\n\t{}".format(e))

try:
    from honeybee_ph_standards.programtypes.default_elec_equip import ph_default_equip
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_standards:\n\t{}".format(e))

try:
    from ph_gh_component_io import gh_io
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from honeybee_ph_rhino.gh_compo_io.program._get_room_data import (
        get_num_bedrooms,
        get_num_dwellings,
        get_num_occupants,
        get_room_floor_area_ft2,
        room_is_dwelling,
    )
    from honeybee_ph_rhino.gh_compo_io.program._schedules import SchedulesCollection
    from honeybee_ph_rhino.gh_compo_io.program.create_elec_equip import STRING_TYPES, _normalize_input_value
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))


# -----------------------------------------------------------------------------


# -- PHX reads this key in the 'user_data' of a PhEquipment: 'merge_process_loads' in PHX/from_HBJSON/cleanup.py
QUANTITY_PER_UNIT = "quantity_per_dwelling_unit"


def build_mel(total_mel, number_of_rooms):
    # type: (float, int) -> ph_equipment.PhCustomAnnualMEL
    """Build the Phius-MF-MEL object."""

    mel_obj = ph_equipment.PhCustomAnnualMEL(_defaults=ph_default_equip["PhCustomAnnualMEL"]["PHIUS"])
    mel_obj.display_name = "Phius-MF-MEL"
    mel_obj.energy_demand = total_mel / number_of_rooms
    mel_obj.comment = "MEL_Dwelling"
    mel_obj.quantity = 1
    return mel_obj


def build_lighting_int(total_lighting_int, number_of_rooms):
    # type: (float, int) -> ph_equipment.PhCustomAnnualLighting
    """Build the Phius-MF-Int-Lighting object."""

    lighting_obj = ph_equipment.PhCustomAnnualLighting(_defaults=ph_default_equip["PhCustomAnnualLighting"]["PHIUS"])
    lighting_obj.display_name = "Phius-MF-Int-Lighting"
    lighting_obj.energy_demand = total_lighting_int / number_of_rooms
    lighting_obj.comment = "LIGHTS_Int_Dwelling"
    lighting_obj.quantity = 1
    return lighting_obj


def build_lighting_ext(total_lighting_ext, number_of_rooms):
    # type: (float, int) -> ph_equipment.PhCustomAnnualLighting
    """Build the Phius-MF-Ext-Lighting object."""

    lighting_obj = ph_equipment.PhCustomAnnualLighting(_defaults=ph_default_equip["PhCustomAnnualLighting"]["PHIUS"])
    lighting_obj.display_name = "Phius-MF-Ext-Lighting"
    lighting_obj.energy_demand = total_lighting_ext / number_of_rooms
    lighting_obj.comment = "LIGHTS_Ext_Dwelling"
    lighting_obj.quantity = 1
    lighting_obj.in_conditioned_space = False
    return lighting_obj


def build_lighting_garage(total_lighting_garage, number_of_rooms):
    # type: (float, int) -> ph_equipment.PhCustomAnnualLighting
    """Build the Phius-MF-Garage-Lighting object."""

    lighting_obj = ph_equipment.PhCustomAnnualLighting(_defaults=ph_default_equip["PhCustomAnnualLighting"]["PHIUS"])
    lighting_obj.display_name = "Phius-MF-Garage-Lighting"
    lighting_obj.energy_demand = total_lighting_garage / number_of_rooms
    lighting_obj.comment = "LIGHTS_Garage"
    lighting_obj.quantity = 1
    lighting_obj.in_conditioned_space = False
    return lighting_obj


# -----------------------------------------------------------------------------
# -- Component Interface


class GHCompo_SetPhiusMFResidentialRoomLoads(object):
    PHIUS_DEFAULTS = [
        ph_equipment.PhDishwasher.phius_default,
        ph_equipment.PhClothesWasher.phius_default,
        ph_equipment.PhClothesDryer.phius_default,
        ph_equipment.PhFridgeFreezer.phius_default,
        ph_equipment.PhCooktop.phius_default,
    ]

    def __init__(
        self,
        _IGH,
        _equipment,
        _total_mel,
        _total_lighting_int,
        _total_lighting_ext,
        _total_lighting_garage,
        _hb_rooms,
        *args,
        **kwargs
    ):
        # type: (gh_io.IGH, list[ph_equipment.PhEquipment],float, float, float, float, list[Room], *Any, **Any) -> None
        self.IGH = _IGH
        self.hb_rooms = _hb_rooms or []
        self.ph_equipment = _equipment or []
        self.total_mel = _total_mel or 0.0
        self.total_lighting_int = _total_lighting_int or 0.0
        self.total_lighting_ext = _total_lighting_ext or 0.0
        self.total_lighting_garage = _total_lighting_garage or 0.0

        self.schedules = SchedulesCollection(
            os.path.join(folders.python_package_path, "honeybee_ph_standards", "schedules")
        )

    @property
    def ready(self):
        # type: () -> bool
        if not self.hb_rooms:
            return False
        return True

    def check_all_rooms_have_people(self):
        # type: () -> None
        """Stop if any HB-Room has no 'People': it is not a dwelling, but would get a share of the loads."""
        names = [rm.display_name for rm in self.hb_rooms if rm.properties.energy.people is None]  # type: ignore
        if names:
            raise ValueError(
                "Error: There is no 'People' property assigned to room: '{}'. Only connect the residential "
                "rooms here. For a corridor or a similar room, use the 'Set Phius Multi-Family Non-Residential "
                "Room Loads' component. If the room is part of a dwelling, use the HB-PH 'Set Dwelling' "
                "component first.".format("', '".join(names))
            )

    def check_all_rooms_are_dwellings(self):
        # type: () -> None
        """Warn about the HB-Rooms which are not dwellings. They still get the loads.

        This does not stop: in a file in which 'Set Dwelling' was never used, no HB-Room is a dwelling.
        """
        names = [rm.display_name for rm in self.hb_rooms if not room_is_dwelling(rm)]
        if not names:
            return

        msg = (
            "Warning: These rooms are not a dwelling: '{}'. Each of them still gets the residential loads. "
            "Only connect the residential rooms here, for example from 'hb_residential_rooms_' of the 'Get Phius "
            "Multi-Family Residential Room Loads' component. If the room is an apartment, use the HB-PH 'Set "
            "Dwelling' component on it first.".format("', '".join(names))
        )
        print(msg)
        self.IGH.warning(msg)

    def create_process_load(self, _ph_equip, _watts, _identifier=None):
        # type: (ph_equipment.PhEquipment, float, str | None) -> Process
        """Create the HB-Process-Load object for a PhEquipment."""
        new_process = Process(
            identifier=_identifier or clean_and_id_ep_string("HBPH_Process"),
            watts=_watts,
            schedule=self.schedules.get_schedule(_ph_equip.__class__.__name__),
            fuel_type="Electricity",
            end_use_category="HBPH_Process",
            radiant_fraction=0,
            latent_fraction=0,
            lost_fraction=0,
        )

        # -- Add the PhEquipment to the new Process Load
        new_process.display_name = _ph_equip.__class__.__name__
        hbph_prop = getattr(new_process.properties, "ph")  # type: ProcessPhProperties
        hbph_prop.ph_equipment = _ph_equip
        return new_process

    def get_full_load_hours(self, _ph_equip):
        # type: (ph_equipment.PhEquipment) -> float
        """Return the annual sum of the schedule of a PhEquipment. This is slow: do it once for each PhEquipment."""
        return sum(self.schedules.get_schedule(_ph_equip.__class__.__name__).values())

    def get_appliances(self):
        # type: () -> list[ph_equipment.PhEquipment]
        """Return the appliances of one dwelling unit: the ones provided, or the Phius default set."""
        return self.ph_equipment or [default() for default in self.PHIUS_DEFAULTS]

    def add_appliances(self, _hb_rooms):
        # type: (list[Room]) -> None
        """Add one set of the appliances to the HB-Rooms of each dwelling, for each of its units.

        Each HB-Room of the dwelling has the PH-Equipment, and PHX counts it once for each unit. Do not put it on one HB-Room only: the Building Segment, set before or after this, can leave
        that HB-Room out of the export.
        """
        # -- One identifier for all the HB-Rooms: PHX then finds the same appliance also if 'Set Dwelling' comes later
        appliances = [
            (equip, self.get_full_load_hours(equip), clean_and_id_ep_string("HBPH_Process"))
            for equip in self.get_appliances()
        ]

        for room_group in group_rooms_by_dwelling(_hb_rooms):
            num_units = max(get_num_dwellings(room_group), 1)
            num_occupants = sum(get_num_occupants(rm) for rm in room_group)
            num_bedrooms = sum(get_num_bedrooms(rm) for rm in room_group)
            floor_area_ft2 = sum(get_room_floor_area_ft2(rm, self.IGH) for rm in room_group)

            for equip, full_load_hours, identifier in appliances:
                kwh_per_unit = equip.annual_energy_kWh(
                    _num_occupants=num_occupants / num_units,
                    _num_units=1,
                    _floor_area_ft2=floor_area_ft2 / num_units,
                    _num_bedrooms=float(num_bedrooms) / num_units,
                )
                watts = kwh_per_unit * num_units * 1000 / full_load_hours / len(room_group)

                # -- The copy keeps the identifier, so PHX still finds the same equipment in each dwelling
                dwelling_equip = equip.duplicate()
                quantity = equip.quantity
                if isinstance(quantity, STRING_TYPES):
                    # Older Create Elec Equip components stored counts as text, including values like "2.0".
                    _, quantity = _normalize_input_value("quantity", quantity, 1)
                quantity = quantity or 1
                dwelling_equip.quantity = quantity * num_units
                dwelling_equip.user_data = dict(equip.user_data or {}, **{QUANTITY_PER_UNIT: quantity})

                process_load = self.create_process_load(dwelling_equip, watts, identifier)
                for hb_room in room_group:
                    hbe_prop = getattr(hb_room.properties, "energy")  # type: RoomEnergyProperties
                    hbe_prop.add_process_load(process_load)

    def add_mel_and_lighting(self, _hb_rooms):
        # type: (list[Room]) -> None
        """Divide the total MEL and lighting evenly, and add them to each HB-Room."""
        number_of_rooms = len(_hb_rooms)
        for equip in (
            build_mel(self.total_mel, number_of_rooms),
            build_lighting_int(self.total_lighting_int, number_of_rooms),
            build_lighting_ext(self.total_lighting_ext, number_of_rooms),
            build_lighting_garage(self.total_lighting_garage, number_of_rooms),
        ):
            process_load = self.create_process_load(
                equip, equip.annual_energy_kWh() * 1000 / self.get_full_load_hours(equip)
            )
            for hb_room in _hb_rooms:
                hbe_prop = getattr(hb_room.properties, "energy")  # type: RoomEnergyProperties
                hbe_prop.add_process_load(process_load)

    def run(self):
        # type: () -> list[Room]

        if not self.ready:
            return self.hb_rooms

        self.check_all_rooms_have_people()
        self.check_all_rooms_are_dwellings()

        hb_rooms_ = [rm.duplicate() for rm in self.hb_rooms]  # type: list[Room]
        self.add_appliances(hb_rooms_)
        self.add_mel_and_lighting(hb_rooms_)

        return hb_rooms_
