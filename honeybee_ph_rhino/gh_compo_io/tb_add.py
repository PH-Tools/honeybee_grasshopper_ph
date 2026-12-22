# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Add Thermal Bridges to Rooms."""

try:
    from typing import Dict, List
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee import room
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_ph.properties.room import RoomPhProperties
    from honeybee_ph.thermal_bridge_collection import ThermalBridgeCollection
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph:\n\t{}".format(e))

try:
    from honeybee_energy_ph.construction import thermal_bridge
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_energy_ph:\n\t{}".format(e))


class GHCompo_AddTBs(object):
    def __init__(self, _hb_rooms, _thermal_bridges):
        # type: (List[room.Room], List[thermal_bridge.PhThermalBridge]) -> None
        self.hb_rooms = _hb_rooms
        self.thermal_bridges = _thermal_bridges

    def run(self):
        # type: () -> List[room.Room]
        """Return copies of the HB Rooms with the Thermal Bridges added.

        HB Rooms that arrive sharing one collection leave sharing one new collection.
        The input HB Rooms are unchanged.
        """
        # -- Skip empty GH items; anything else that is not a Thermal Bridge raises.
        additions = ThermalBridgeCollection(tb for tb in self.thermal_bridges if tb is not None)
        new_collections = {}  # type: Dict[int, ThermalBridgeCollection]
        hb_rooms_ = []
        for hb_room in self.hb_rooms:
            new_room = hb_room.duplicate()
            rm_prop_ph = getattr(new_room.properties, "ph")  # type: RoomPhProperties
            current = rm_prop_ph.thermal_bridges
            if id(current) not in new_collections:
                new_collections[id(current)] = current.with_added(additions)
            rm_prop_ph.thermal_bridges = new_collections[id(current)]
            hb_rooms_.append(new_room)

        return hb_rooms_
