# -*- Python Version: 2.7 -*-
# -*- coding: utf-8 -*-

"""GHCompo Interface: HBPH - Create SHW System."""

from uuid import UUID, uuid5

try:
    from typing import List, Optional, Union
except ImportError:
    pass  # IronPython 2.7

try:  # import the honeybee extension
    from honeybee.room import Room
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:  # import the honeybee-energy extension
    from honeybee_energy import shw
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_energy:\n\t{}".format(e))

try:
    from honeybee_phhvac import hot_water_devices, hot_water_piping, hot_water_piping_method, hot_water_system
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_energy_ph:\n\t{}".format(e))

try:
    from honeybee_ph_rhino import gh_io
    from honeybee_ph_rhino.gh_compo_io import ghio_validators
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))


# -- System identifiers derive from this namespace and the component's solve key.
_SYSTEM_ID_NAMESPACE = UUID("e8a35c72-41f9-4b06-9d2e-7c5b0a18f4d3")


class GHCompo_CreateSHWSystem(object):
    """Interface for collect and clean SHW System user-inputs."""

    display_name = ghio_validators.HBName("display_name", default="SHW System")
    efficiency = ghio_validators.FloatPercentage("efficiency")
    loss_coeff = ghio_validators.UnitW_K("loss_coeff")

    def __init__(
        self,
        _IGH,
        display_name,
        tank_1,
        tank_2,
        buffer_tank,
        solar_tank,
        heaters,
        distribution_piping,
        _num_tap_points,
        recirc_piping,
        piping_method=None,
    ):
        # type: (gh_io.IGH, str, Optional[hot_water_devices.PhHvacHotWaterTank], Optional[hot_water_devices.PhHvacHotWaterTank], Optional[hot_water_devices.PhHvacHotWaterTank], Optional[hot_water_devices.PhHvacHotWaterTank], List, List, Optional[int], List, Optional[hot_water_piping_method._PhHwPipingMethodBase]) -> None
        """piping_method is optional, last, so saved canvases that call without it still run."""
        self.IGH = _IGH
        self.display_name = display_name or "SHW System"  # -- The validator's own default is random
        self.tank_1 = tank_1
        self.tank_2 = tank_2
        self.buffer_tank = buffer_tank
        self.solar_tank = solar_tank
        self.heaters = heaters
        self.distribution_piping = distribution_piping
        self.number_tap_points = _num_tap_points
        self.recirc_piping = recirc_piping
        self.piping_method = piping_method

    def run(self):
        # type: () -> hot_water_system.PhHotWaterSystem
        """Create a new PH-HVAC Hot Water System object.

        The system owns copies of its tanks, heaters, pipes and piping method, so the inputs stay unchanged.
        """
        ph_hvac_hw_sys = hot_water_system.PhHotWaterSystem()
        # -- Stable across recomputes, so an unchanged recompute equals a held copy.
        ph_hvac_hw_sys.identifier = str(uuid5(_SYSTEM_ID_NAMESPACE, self.IGH.component_solve_key()))

        # -- Basic Attributes
        ph_hvac_hw_sys.display_name = self.display_name
        ph_hvac_hw_sys.number_tap_points = self.number_tap_points

        # -- Add any Tanks
        if self.tank_1:
            ph_hvac_hw_sys.tank_1 = self.tank_1.duplicate()
        if self.tank_2:
            ph_hvac_hw_sys.tank_2 = self.tank_2.duplicate()
        if self.buffer_tank:
            ph_hvac_hw_sys.tank_buffer = self.buffer_tank.duplicate()
        if self.solar_tank:
            ph_hvac_hw_sys.tank_solar = self.solar_tank.duplicate()

        # -- Add any Heaters
        for heater in self.heaters:
            if heater:
                ph_hvac_hw_sys.add_heater(heater.duplicate())

        # -- Add any Piping
        for distribution_piping in self.distribution_piping:
            ph_hvac_hw_sys.add_distribution_piping(distribution_piping.duplicate())
        for recirc_piping in self.recirc_piping:
            ph_hvac_hw_sys.add_recirc_piping(recirc_piping.duplicate())

        # -- Add the Piping calculation method. With none, the exporter uses its own default.
        if self.piping_method is not None:
            if not isinstance(self.piping_method, hot_water_piping_method._PhHwPipingMethodBase):
                raise ValueError(
                    "Error: 'piping_method_' takes the output of an 'HBPH - Create SHW Piping Method' component. "
                    "Got: {}".format(self.piping_method)
                )
            ph_hvac_hw_sys.piping_method = self.piping_method.duplicate()

        return ph_hvac_hw_sys
