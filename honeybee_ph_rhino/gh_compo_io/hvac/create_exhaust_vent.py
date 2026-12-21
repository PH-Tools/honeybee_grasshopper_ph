# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Create Exhaust Ventilator."""

from uuid import UUID, uuid5

try:
    from typing import Dict, Optional
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee_ph_rhino import gh_io
    from honeybee_ph_rhino.gh_compo_io import ghio_validators
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from honeybee_ph_utils import input_tools
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_utils:\n\t{}".format(e))

try:
    from honeybee_phhvac import ventilation
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))


# -- Exhaust Ventilator identifiers derive from this namespace and the component's solve key.
_EXHAUST_VENT_ID_NAMESPACE = UUID("e4d6b92d-92e3-4106-845f-8d362183be74")


class GHCompo_CreateExhaustVent(object):
    device_classes = {
        1: ventilation.ExhaustVentDryer,
        2: ventilation.ExhaustVentKitchenHood,
        3: ventilation.ExhaustVentUserDefined,
    }  # type: (Dict[int, type[ventilation._ExhaustVentilatorBase]])

    valid_device_types = [
        "1-Dryer",
        "2-Kitchen Hood",
        "3-User Defined",
    ]

    flow_rate_m3s = ghio_validators.UnitM3_S("flow_rate_m3s", default=0.0)
    annual_runtime_minutes = ghio_validators.FloatPositiveValue("annual_runtime_minutes", default=0.0)
    quantity = ghio_validators.IntegerPositiveValueOrZero("quantity", default=1)

    def __init__(self, _IGH, _name, _type, _flow_rate_m3s, _annual_runtime_minutes, _quantity=None):
        # type: (gh_io.IGH, Optional[str], str, Optional[str], Optional[float], Optional[int]) -> None
        self.IGH = _IGH
        self.name = _name
        self.system_type = _type
        self.flow_rate_m3s = _flow_rate_m3s
        self.annual_runtime_minutes = _annual_runtime_minutes or 0.0  # -- Blank text too
        # -- Keyword with a default so a component saved before the '_quantity' input still runs.
        # -- The validator truncates, so refuse a fractional count rather than round 0.9 down to none.
        if isinstance(_quantity, float) and not _quantity.is_integer():
            raise ValueError("Error: input for '_quantity' must be a whole number, got {}.".format(_quantity))
        self.quantity = _quantity

    @property
    def system_type(self):
        # type: () -> Optional[int]
        return self._system_type

    @system_type.setter
    def system_type(self, _in):
        self._system_type = input_tools.input_to_int(_in)

    def run(self):
        # type: () -> Optional[ventilation._ExhaustVentilatorBase]

        if not self.system_type:
            msg = "Set the '_system_type' to continue"
            self.IGH.warning(msg)
            return None

        # -- Figure out which Vent Device type is being built
        try:
            device_class = self.device_classes[self.system_type]
        except KeyError:
            raise Exception(
                "Error: Input Device type: '{}' not supported by this GH-Component. "
                "Please only input:{}".format(self.system_type, self.valid_device_types)
            )

        # --- Build the Vent. Device
        vent_device_ = device_class()
        # -- Stable across recomputes, so an unchanged recompute equals a held copy.
        vent_device_.identifier = str(uuid5(_EXHAUST_VENT_ID_NAMESPACE, self.IGH.component_solve_key()))
        if self.name:  # -- Else the type's own default name
            vent_device_.display_name = self.name
        vent_device_.annual_runtime_minutes = self.annual_runtime_minutes
        vent_device_.quantity = self.quantity
        vent_device_.exhaust_flow_rate_m3s = self.flow_rate_m3s

        return vent_device_
