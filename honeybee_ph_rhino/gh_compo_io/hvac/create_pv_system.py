# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Create PV System."""

from uuid import UUID, uuid5

try:
    from typing import Any
except ImportError:
    pass  # IronPython 2.7

try:
    from ph_units import converter, parser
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


def _power_as_kw(_array_size):
    # type: (Any) -> Any
    """Return an array size in a unit of power ("6500 W") as a number in kW, and any other size as it is."""
    value, units = parser.parse_input(str(_array_size))
    if not (value and units):
        return _array_size
    try:
        return converter.convert(value, units, "KW")
    except Exception:
        return _array_size  # -- An area, or not a unit: UnitM2 converts it or refuses it


class GHCompo_CreatePVDevice(object):
    annual_yield = ghio_validators.UnitKWH("annual_yield", default=0.0)
    utilization_factor = ghio_validators.FloatPercentage("utilization_factor", default=1.0)
    array_size = ghio_validators.UnitM2("array_size", default=0.0)
    # -- Left as None, each exporter picks its own value
    location_type = ghio_validators.Selection("location_", options=["1-On-Site", "2-Off-Site"])
    onsite_utilization_type = ghio_validators.Selection(
        "onsite_utilization_", options=["1-User Defined", "2-PV Utilization Calculator"]
    )
    offsite_utilization_type = ghio_validators.Selection(
        "offsite_utilization_",
        options=["1-Directly Owned", "2-Community", "3-Virtual Power Purchase Agreement", "4-RECs"],
    )

    def __init__(
        self,
        _IGH,
        _display_name,
        _annual_yield,
        _array_size,
        _utilization_factor,
        _location=None,
        _onsite_utilization=None,
        _offsite_utilization=None,
        *args,
        **kwargs
    ):
        # type: (gh_io.IGH, str, float, float, float, Any, Any, Any, *Any, **Any) -> None
        self.IGH = _IGH
        self.display_name = _display_name or "__unnamed_pv_system__"
        self.annual_yield = _annual_yield
        self.array_size_input = _power_as_kw(_array_size)
        self.array_size = self.array_size_input
        self.utilization_factor_input = _utilization_factor
        self.utilization_factor = _utilization_factor
        self.location_type = _location
        self.onsite_utilization_type = _onsite_utilization
        self.offsite_utilization_type = _offsite_utilization

    def check_array_size_units(self):
        # type: () -> None
        """Say how the array size is read; warn when it was given as an area (never a capacity)."""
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
                "_array_size was given as an area ({!r}), and {} is stored. "
                "Honeybee-PH and the exporters read array_size as the array's capacity (kW), not its area: "
                "give the capacity in kW.".format(str(self.array_size_input), self.array_size)
            )

    def check_choices(self):
        # type: () -> None
        """Warn about inputs which WUFI-Passive and METr do not use, or which their exports would fill differently."""
        if self.location_type == 2:
            if self.onsite_utilization_type is not None:
                self.IGH.warning("onsite_utilization_ is not used: the array is off-site.")
            if self.offsite_utilization_type is None:
                self.IGH.warning(
                    "Set the offsite_utilization_ of this off-site array. "
                    "Without it, the METr export says community and the WUFI-Passive export says directly owned."
                )
            return
        if self.offsite_utilization_type is not None:
            self.IGH.warning(
                "offsite_utilization_ is not used: the array is on-site. For off-site, set location_ to 2."
            )
        if self.onsite_utilization_type == 2 and self.utilization_factor_input is not None:
            self.IGH.warning("_utilization_factor is not used: the PV utilization calculator finds it.")

    def run(self):
        # type: () -> PhPhotovoltaicDevice
        self.check_array_size_units()
        self.check_choices()
        pv_sys = PhPhotovoltaicDevice()
        # -- Stable across recomputes, so an unchanged recompute equals a held copy.
        pv_sys.identifier = str(uuid5(_PV_ID_NAMESPACE, self.IGH.component_solve_key()))
        pv_sys.display_name = self.display_name
        pv_sys.photovoltaic_renewable_energy = self.annual_yield
        pv_sys.array_size = self.array_size
        pv_sys.utilization_factor = self.utilization_factor
        pv_sys.location_type = self.location_type
        pv_sys.onsite_utilization_type = self.onsite_utilization_type
        pv_sys.offsite_utilization_type = self.offsite_utilization_type
        return pv_sys
