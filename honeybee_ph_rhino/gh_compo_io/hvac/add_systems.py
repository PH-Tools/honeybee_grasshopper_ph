# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Add Mech Systems."""

try:
    from typing import Any, List, Optional, Union
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee import room
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_phhvac import heat_pumps, heating, ventilation
    from honeybee_phhvac.properties.room import RoomPhHvacProperties
    from honeybee_phhvac.supportive_device import PhSupportiveDevice
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))


class GHCompo_AddMechSystems(object):
    def __init__(self, _vent_sys, _conditioning_systems, _supportive_devices=[], _hb_rooms=[], *args, **kwargs):
        # type: (ventilation.PhVentilationSystem, List[Union[heating.PhHeatingSystem, heat_pumps.PhHeatPumpSystem]], List[PhSupportiveDevice], List[room.Room],  *Any, **Any) -> None

        self.ventilation_system = _vent_sys
        self.conditioning_systems = [s for s in _conditioning_systems if s]
        self.supportive_devices = [d for d in _supportive_devices if d]
        self.hb_rooms = _hb_rooms

    def _shared_ventilation_system(self):
        # type: () -> Optional[ventilation.PhVentilationSystem]
        """The input system, read-only once, so every output HB Room shares one object. None keeps each HB Room's own."""
        if not self.ventilation_system:
            return None
        if not self.ventilation_system.ventilation_unit:
            raise ValueError(
                "The Ventilation System '{}' ({}) has no Ventilator (ERV/HRV), so it cannot serve the HB Rooms {}. "
                "Connect a Ventilator to its Create Ventilation System component.".format(
                    self.ventilation_system.display_name,
                    self.ventilation_system.identifier,
                    [rm.display_name for rm in self.hb_rooms],
                )
            )
        return self.ventilation_system.as_read_only()

    def run(self):
        # type: () -> List[room.Room]
        # -- Checked before any HB Room is copied: a bad input changes nothing and drops nothing.
        ventilation_system = self._shared_ventilation_system()
        # -- Read-only once, so every HB Room shares one object per system or device (the inputs stay editable).
        heat_pump_systems = [s for s in self.conditioning_systems if isinstance(s, heat_pumps.PhHeatPumpSystem)]
        heating_systems = [
            s.as_read_only() for s in self.conditioning_systems if not isinstance(s, heat_pumps.PhHeatPumpSystem)
        ]
        supportive_devices = [device.as_read_only() for device in self.supportive_devices]

        hb_rooms_ = []
        for hb_room in self.hb_rooms:
            new_room = hb_room.duplicate()
            new_hvac = getattr(new_room.properties, "ph_hvac")  # type: RoomPhHvacProperties

            # ---------------------------------------------------------------------------
            # -- Fresh-Air Ventilation. None keeps the HB Room's own system.
            if ventilation_system:
                new_hvac.set_ventilation_system(ventilation_system)

            # ---------------------------------------------------------------------------
            # -- Space Heating / Cooling
            for heating_system in heating_systems:
                new_hvac.add_heating_system(heating_system)
            for heat_pump_system in heat_pump_systems:
                new_hvac.add_heat_pump_system(heat_pump_system)

            # ---------------------------------------------------------------------------
            # -- Supportive Devices
            for supportive_device in supportive_devices:
                new_hvac.add_supportive_device(supportive_device)

            hb_rooms_.append(new_room)

        return hb_rooms_
