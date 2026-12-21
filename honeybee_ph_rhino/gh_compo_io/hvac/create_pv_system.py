# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Create PV System."""

from uuid import UUID, uuid5

try:
    from typing import Any
except ImportError:
    pass  # IronPython 2.7

try:
    from ph_units import parser
except ImportError as e:
    raise ImportError("\nFailed to import ph_units:\n\t{}".format(e))

try:
    from honeybee_ph_rhino import gh_io
    from honeybee_ph_rhino.gh_compo_io import ghio_validators
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from honeybee_phhvac.renewable_devices import PhPhotovoltaicDevice
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))

# -- PV array identifiers derive from this namespace and the component's solve key.
_PV_ID_NAMESPACE = UUID("afac3735-eb51-4dd1-a60d-6446414d53d1")


class GHCompo_CreatePVDevice(object):
    annual_yield = ghio_validators.UnitKWH("annual_yield", default=0.0)
    utilization_factor = ghio_validators.FloatPercentage("utilization_factor", default=1.0)
    array_size = ghio_validators.UnitM2("array_size", default=0.0)

    def __init__(self, _IGH, _display_name, _annual_yield, _array_size, _utilization_factor, *args, **kwargs):
        # type: (gh_io.IGH, str, float, float, float, *Any, **Any) -> None
        self.IGH = _IGH
        self.display_name = _display_name or "__unnamed_pv_system__"
        self.annual_yield = _annual_yield
        self.array_size_input = _array_size
        self.array_size = _array_size
        self.utilization_factor = _utilization_factor

    def check_array_size_units(self):
        # type: () -> None
        """Say how the array size is read; warn when it was given with units (an area is never a capacity)."""
        if self.array_size_input is None:
            return
        _, units = parser.parse_input(str(self.array_size_input))
        if not units:
            # -- The input was long labelled an area: say how a bare number is read.
            self.IGH.remark(
                "_array_size {} is stored as the array's capacity (kW), not its area.".format(self.array_size)
            )
        else:
            self.IGH.warning(
                "_array_size was given with units ({!r}), so it was converted as an area and {} is stored. "
                "Honeybee-PH and the exporters read array_size as the array's capacity (kW), not its area: "
                "give the capacity as a number without units.".format(str(self.array_size_input), self.array_size)
            )

    def run(self):
        # type: () -> PhPhotovoltaicDevice
        self.check_array_size_units()
        pv_sys = PhPhotovoltaicDevice()
        # -- Stable across recomputes, so an unchanged recompute equals a held copy.
        pv_sys.identifier = str(uuid5(_PV_ID_NAMESPACE, self.IGH.component_solve_key()))
        pv_sys.display_name = self.display_name
        pv_sys.photovoltaic_renewable_energy = self.annual_yield
        pv_sys.array_size = self.array_size
        pv_sys.utilization_factor = self.utilization_factor
        return pv_sys
