# -*- Python Version: 2.7 -*-
# -*- coding: utf-8 -*-

"""GHCompo Interface: HBPH - Create SHW Tank."""

from uuid import UUID, uuid5

try:
    from honeybee_phhvac import hot_water_devices
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))

# -- Tank identifiers derive from this namespace and the component's solve key.
_TANK_ID_NAMESPACE = UUID("6f1d2b84-5c3e-4a97-b0d8-2e9c7a4f1b36")


class GHCompo_CreateSHWTank(object):
    def __init__(
        self,
        _tank_type,
        _display_name_,
        _quantity,
        _for_solar,
        _heat_loss_rate,
        _volume,
        _standby_frac,
        _in_conditioned_space,
        _location_temp,
        _water_temp,
        _IGH=None,
    ):
        """_IGH is optional, last, so saved canvases that call without it still run (a new identifier each solve)."""
        self.IGH = _IGH
        self.tank_type = _tank_type
        self.display_name = _display_name_
        self.quantity = _quantity
        self.for_solar = _for_solar
        self.heat_loss_rate = _heat_loss_rate
        self.volume = _volume
        self.standby_frac = _standby_frac
        self.in_conditioned_space = _in_conditioned_space
        self.location_temp = _location_temp
        self.water_temp = _water_temp

    def run(self):
        # Create Storage Tank
        storage_tank = hot_water_devices.PhHvacHotWaterTank()
        if self.IGH is not None:
            # -- Stable across recomputes, so an unchanged recompute equals a held copy.
            storage_tank.identifier = str(uuid5(_TANK_ID_NAMESPACE, self.IGH.component_solve_key()))

        # -- A given 0 (tank type '0-No storage tank', no tanks, no volume or losses, 0 C) is a value, not a missing input.
        given = lambda value, default: default if value is None or value == "" else value
        storage_tank.tank_type = given(self.tank_type, storage_tank.tank_type)
        storage_tank.display_name = self.display_name or storage_tank.display_name
        storage_tank.quantity = given(self.quantity, storage_tank.quantity)

        if self.for_solar is not None:
            storage_tank.solar_connection = self.for_solar

        storage_tank.standby_losses = given(self.heat_loss_rate, storage_tank.standby_losses)
        storage_tank.storage_capacity = given(self.volume, storage_tank.storage_capacity)
        storage_tank.standby_fraction = given(self.standby_frac, storage_tank.standby_fraction)

        if self.in_conditioned_space is not None:
            storage_tank.in_conditioned_space = self.in_conditioned_space

        storage_tank.room_temp = given(self.location_temp, 20)
        storage_tank.water_temp = given(self.water_temp, 60)

        return storage_tank
