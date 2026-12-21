# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Add Mech Supportive Devices"""

try:
    from typing import Any, List
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee import room
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_phhvac.properties.room import RoomPhHvacProperties
    from honeybee_phhvac.supportive_device import PhSupportiveDevice
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))


class GHCompo_AddMechSupportiveDevices(object):
    def __init__(self, _supportive_devices, _hb_rooms, *args, **kwargs):
        # type: (List[PhSupportiveDevice], List[room.Room], *Any, **Any) -> None
        self.supportive_devices = [d for d in _supportive_devices if d]
        self.hb_rooms = _hb_rooms

    def run(self):
        # type: () -> List[room.Room]
        """Return copies of the HB Rooms, each served by every input device as well as its own."""
        # -- Read-only once, so every HB Room shares one object per device (the inputs stay editable).
        shared = [device.as_read_only() for device in self.supportive_devices]

        hb_rooms_ = []
        for hb_room in self.hb_rooms:
            new_room = hb_room.duplicate()  # -- Its 'ph_hvac' properties are hosted by the new HB Room
            new_hvac = getattr(new_room.properties, "ph_hvac")  # type: RoomPhHvacProperties
            for supportive_device in shared:
                new_hvac.add_supportive_device(supportive_device)
                print(
                    "Adding Supportive-Device '{}' to HB-Room: '{}'".format(
                        supportive_device.display_name, new_room.display_name
                    )
                )
            hb_rooms_.append(new_room)

        return hb_rooms_
