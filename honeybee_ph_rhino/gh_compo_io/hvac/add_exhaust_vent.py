# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Add Exhaust Ventilators."""

try:
    from typing import List
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee import room
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_ph_rhino import gh_io
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from honeybee_phhvac.properties.room import RoomPhHvacProperties
    from honeybee_phhvac.ventilation import _ExhaustVentilatorBase
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))


class GHCompo_AddExhaustVent(object):
    def __init__(self, IGH, _exhaust_vent_devices, _hb_rooms):
        # type: (gh_io.IGH, List[_ExhaustVentilatorBase], List[room.Room]) -> None
        self.IGH = IGH
        self.exhaust_vent_devices = [d for d in _exhaust_vent_devices if d]
        self.hb_rooms = _hb_rooms

    def run(self):
        # type: () -> List[room.Room]
        """Return copies of the HB Rooms, each served by every input device as well as its own."""
        # -- Read-only once, so every HB Room shares one object per device (the inputs stay editable).
        shared = [device.as_read_only() for device in self.exhaust_vent_devices]

        hb_rooms_ = []
        for hb_room in self.hb_rooms:
            new_room = hb_room.duplicate()  # -- Its 'ph_hvac' properties are hosted by the new HB Room
            new_hvac = getattr(new_room.properties, "ph_hvac")  # type: RoomPhHvacProperties
            for exhaust_device in shared:
                new_hvac.add_exhaust_vent_device(exhaust_device)
                print(
                    "Adding Exhaust-Device '{}' to HB-Room: '{}'".format(
                        exhaust_device.display_name, new_room.display_name
                    )
                )
            hb_rooms_.append(new_room)

        return hb_rooms_
