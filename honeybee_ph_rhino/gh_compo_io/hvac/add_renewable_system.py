# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Add Renewable Energy Systems."""

try:
    from typing import Any, List
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee_ph_rhino import gh_io
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from honeybee import room
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_phhvac.properties.room import RoomPhHvacProperties
    from honeybee_phhvac.renewable_devices import PhRenewableEnergyDevice
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))


class GHCompo_AddRenewableEnergyDevices(object):
    def __init__(self, _IGH, _renewable_devices=[], _hb_rooms=[], *args, **kwargs):
        # type: (gh_io.IGH, List[PhRenewableEnergyDevice], List[room.Room], *Any, **Any) -> None
        self.IGH = _IGH
        self.renewable_devices = [d for d in _renewable_devices if d]
        self.hb_rooms = _hb_rooms

    def run(self):
        # type: () -> List[room.Room]
        """Return copies of the HB Rooms, each served by every input array as well as its own."""
        # -- Read-only once, so every HB Room shares one object per array (the inputs stay editable).
        shared = [device.as_read_only() for device in self.renewable_devices]

        hb_rooms_ = []
        for hb_room in self.hb_rooms:
            new_room = hb_room.duplicate()  # -- Its 'ph_hvac' properties are hosted by the new HB Room
            new_hvac = getattr(new_room.properties, "ph_hvac")  # type: RoomPhHvacProperties
            for renewable_device in shared:
                new_hvac.add_renewable_device(renewable_device)
                print(
                    "Adding Renewable-Device '{}' to HB-Room: '{}'".format(
                        renewable_device.display_name, new_room.display_name
                    )
                )
            hb_rooms_.append(new_room)

        return hb_rooms_
