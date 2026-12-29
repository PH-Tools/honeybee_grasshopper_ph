# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Create Space Conditioning System."""

# Use copy so that specific equipments can overwrite base with their own hints
from copy import copy
from uuid import UUID, uuid5

try:
    from typing import Any, Dict, Iterable, List, Optional, Type, Union
except ImportError:
    pass  # IronPython 2.7

try:
    from GhPython import Component  # type: ignore
except ImportError:
    pass  # Outside Grasshopper

try:
    from honeybee_ph_rhino import gh_io
    from honeybee_ph_rhino.gh_compo_io import ghio_validators
    from honeybee_ph_rhino.gh_io import ComponentInput
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from honeybee_phhvac import fuels, heat_pumps, heating
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))

try:
    from honeybee_ph_utils import input_tools
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_utils:\n\t{}".format(e))

try:
    from ph_units import converter, parser
except ImportError as e:
    raise ImportError("\nFailed to import ph-units:\n\t{}".format(e))


# -- Space Conditioning System identifiers derive from this namespace and the component's solve key.
_SPACE_CONDITIONING_ID_NAMESPACE = UUID("d8a88cc5-af85-4ec7-9879-14c1ddc61558")

# -- The numbered fuel options of each boiler type ('fuel' input)
_BOILER_FUELS = {
    heating.PhHeatingFossilBoiler: {1: fuels.NATURAL_GAS, 2: fuels.OIL},
    heating.PhHeatingWoodBoiler: {3: fuels.WOOD_LOG, 4: fuels.WOOD_PELLET},
}  # type: Dict[type, Dict[int, str]]


# -- The performance inputs of a heat pump, which cannot be zero or less.
_HEAT_PUMP_PERFORMANCE = ("annual_COP", "total_system_perf_ratio", "monthly_COPS")

# -- The list inputs of a monthly heat pump, which has two rating points.
_MONTHLY_POINTS = ("monthly_COPS", "monthly_temps")

# -- The input for each cooling mode of a heat pump's Cooling Params
_COOLING_INPUTS = (
    ("ventilation", "_cooling_params_ventilation_air"),
    ("recirculation", "_cooling_params_recirculation_air"),
    ("dehumidification", "_cooling_params_dehumidification"),
    ("panel", "_cooling_params_chilled_panel"),
)


# -----------------------------------------------------------------------------
# Setup the component input node groups


inputs_base = {
    1: ComponentInput(
        _name="_display_name",
        _description="(str) Optional display name for the heating system.",
        _type_hint=Component.NewStrHint(),
    ),
    2: ComponentInput(
        _name="_percent_bldg_heating_covered",
        _description="(float) default=1.0 The fraction of the building's total heating covered by this system (0-1.0)",
        _type_hint=Component.NewFloatHint(),
    ),
    5: ComponentInput(
        _name="----------------------------",
        _description="",
        _type_hint=Component.NewFloatHint(),
    ),
}

inputs_direct_electric = copy(inputs_base)
inputs_direct_electric.update({})

inputs_fossil_boiler = copy(inputs_base)
inputs_fossil_boiler.update(
    {
        3: ComponentInput(_name="fuel", _description='Select Fuel type: "1-Natural-Gas" or "2-Oil"'),
    }
)

inputs_wood_boiler = copy(inputs_base)
inputs_wood_boiler.update(
    {
        3: ComponentInput(_name="fuel", _description='Select Fuel type: "3-Logs" or "4-Pellets"'),
    }
)

inputs_district_heat = copy(inputs_base)
inputs_district_heat.update(
    {
        3: ComponentInput(_name="energy_carrier", _description="Select Energy Carrier."),
    }
)

inputs_heat_pump_annual = copy(inputs_base)
inputs_heat_pump_annual.update(
    {
        3: ComponentInput(
            _name="annual_COP",
            _description="COP: energy-out/energy-in. If only the 'total_system_perf_ratio' is input, this is its inverse. "
            "If neither is input, it is 2.5.",
            _type_hint=Component.NewStrHint(),
        ),
        4: ComponentInput(
            _name="total_system_perf_ratio",
            _description="Inverse of the COP. energy-in/energy-out. If blank, it is calculated from the 'annual_COP'. "
            "If both are input, they have to agree.",
            _type_hint=Component.NewStrHint(),
        ),
        6: ComponentInput(
            _name="_percent_bldg_cooling_covered",
            _description="(float) default=1.0 The fraction of the building's total cooling covered by this system (0-1.0). Used only if any cooling params are connected.",
        ),
        7: ComponentInput(_name="_cooling_params_ventilation_air", _description=""),
        8: ComponentInput(_name="_cooling_params_recirculation_air", _description=""),
        9: ComponentInput(_name="_cooling_params_dehumidification", _description=""),
        10: ComponentInput(_name="_cooling_params_chilled_panel", _description=""),
    }
)

inputs_heat_pump_monthly = copy(inputs_base)
inputs_heat_pump_monthly.update(
    {
        3: ComponentInput(
            _name="monthly_COPS",
            _description="(list[float]): One or two COP values, one for each rating point. "
            "A single value is used for both points.",
            _access=1,
            _type_hint=Component.NewStrHint(),
            _target_unit="W/W",
        ),
        4: ComponentInput(
            _name="monthly_temps",
            _description="(list[float]): One or two ambient temp [deg C] values, one for each rating point, "
            "in the same order as the COP values. A single value is used for both points.",
            _access=1,
            _type_hint=Component.NewStrHint(),
            _target_unit="C",
        ),
        6: ComponentInput(
            _name="_percent_bldg_cooling_covered",
            _description="(float) default=1.0 The fraction of the building's total cooling covered by this system (0-1.0). Used only if any cooling params are connected.",
        ),
        7: ComponentInput(_name="_cooling_params_ventilation_air", _description=""),
        8: ComponentInput(_name="_cooling_params_recirculation_air", _description=""),
        9: ComponentInput(_name="_cooling_params_dehumidification", _description=""),
        10: ComponentInput(_name="_cooling_params_chilled_panel", _description=""),
    }
)

# -----------------------------------------------------------------------------


input_groups = {
    1: inputs_direct_electric,
    2: inputs_fossil_boiler,
    3: inputs_wood_boiler,
    4: inputs_district_heat,
    5: inputs_heat_pump_annual,
    6: inputs_heat_pump_monthly,
}


# -----------------------------------------------------------------------------


def get_component_inputs(_system_type):
    # type: (str) -> dict
    """Select the component input-node group based on the 'heating_type' specified"""

    if not _system_type:
        return {}

    input_type_id = gh_io.input_to_int(_system_type)
    if not input_type_id:
        raise Exception('Error: Heating type ID: "{}" is not a valid equip type.'.format(input_type_id))

    try:
        return input_groups[input_type_id]
    except KeyError:
        raise Exception('Error: Heating type ID: "{}" is not a valid equip type.'.format(input_type_id))


def get_component_input_by_name(_input_group, _name):
    # type: (Dict[int, ComponentInput], str) -> Optional[ComponentInput]
    """Get the component input from the input group by name."""
    for k, v in _input_group.items():
        if v.name == _name:
            return v


def is_blank(_input):
    # type: (Any) -> bool
    """True for an input left empty (None, blank text or an empty list). A typed 0 or False is not blank."""
    return _input is None or (hasattr(_input, "__len__") and len(_input) == 0)


def boiler_fuel(_system_class, _input):
    # type: (type, Any) -> str
    """Return the Honeybee-PH fuel name for a boiler's 'fuel' input: an option ("2-Oil", 2) or a fuel name ("oil")."""
    options = _BOILER_FUELS[_system_class]
    name = str(_input).strip().upper().replace("-", "_").replace(" ", "_")
    if name in options.values():
        return name
    try:
        return options[input_tools.input_to_int(_input)]
    except Exception:
        raise ValueError(
            "Error: fuel '{}' is not an option for this boiler. Please only input: {}".format(
                _input, ", ".join("{}-{}".format(k, options[k]) for k in sorted(options))
            )
        )


def performance_value(_name, _input):
    # type: (str, Any) -> Any
    """Return a heat pump's COP or performance ratio (or list of them) as floats. Raise ValueError for 0 or less."""
    if isinstance(_input, (list, tuple, set)):
        return [performance_value(_name, value) for value in _input]
    try:
        value = float(_input)
    except (TypeError, ValueError):
        raise ValueError("Error: input for '{}' must be a number. Got: {!r}.".format(_name, _input))
    if not value > 0:
        raise ValueError("Error: input for '{}' must be greater than 0. Got: {}.".format(_name, _input))
    return value


def check_monthly_points(_name, _input):
    # type: (str, Any) -> None
    """Raise ValueError for more values than a monthly heat pump has rating points. It would drop them silently."""
    if isinstance(_input, (list, tuple, set)) and len(_input) > 2:
        raise ValueError(
            "Error: input for '{}' takes one or two values. Got: {}. A monthly heat pump has only two "
            "rating points.".format(_name, len(_input))
        )


def are_inverse(_cop, _ratio):
    # type: (float, float) -> bool
    """True if the ratio is within 0.005 of 1/COP, or the COP is within 0.05 of 1/ratio.

    That is the most that rounding a ratio to 2 decimals, or a COP to 1 decimal, can change it.
    """
    tolerance = 1e-9  # -- So that a value exactly halfway, such as 0.13 for a COP of 8, agrees
    return abs(1.0 / _cop - _ratio) <= 0.005 + tolerance or abs(1.0 / _ratio - _cop) <= 0.05 + tolerance


class GHCompo_CreateSpaceConditioningSystem(object):
    system_classes = {
        1: heating.PhHeatingDirectElectric,
        2: heating.PhHeatingFossilBoiler,
        3: heating.PhHeatingWoodBoiler,
        4: heating.PhHeatingDistrict,
        5: heat_pumps.PhHeatPumpAnnual,
        6: heat_pumps.PhHeatPumpRatedMonthly,
    }  # type: Dict[int, Type[Union[heating.PhHeatingSystem, heat_pumps.PhHeatPumpSystem]]]

    valid_system_types = [
        "1-direct_electric",
        "2-fossil_boiler",
        "3-wood_boiler",
        "4-district_heat",
        "5-heat_pump_annual",
        "6-heat_pump_monthly",
    ]

    heating_percent_coverage = ghio_validators.FloatPercentage("heating_percent_coverage", default=1.0)
    cooling_percent_coverage = ghio_validators.FloatPercentage("cooling_percent_coverage", default=1.0)

    def __init__(self, _IGH, _system_type, _input_dict, *args, **kwargs):
        # type: (gh_io.IGH, int, Dict[str, Any], *Any, **Any) -> None
        self.IGH = _IGH
        self.system_type = _system_type
        self.input_dict = _input_dict
        # -- These inputs' names start with "_", so they are not found as attributes of the system in run().
        self.heating_percent_coverage = self._input_or("_percent_bldg_heating_covered", None)
        self.cooling_percent_coverage = self._input_or("_percent_bldg_cooling_covered", None)
        self.display_name = self._input_or("_display_name", "__unnamed_system__")

    def _input_or(self, _name, _default):
        # type: (str, Any) -> Any
        """Return a component input's value, or the default if it is missing or blank."""
        value = self.input_dict.get(_name, None)
        return _default if is_blank(value) else value

    @property
    def system_type(self):
        # type: () -> Optional[int]
        return self._system_type

    @system_type.setter
    def system_type(self, _in):
        self._system_type = input_tools.input_to_int(_in)

    @property
    def gh_component_input_group(self):
        # type: () -> Dict[int, ComponentInput]
        """Get the GH-Component input group dict for this system type."""
        if self.system_type:
            return get_component_inputs(str(self.system_type))
        else:
            return {}

    def convert_input(self, _input, _target_unit):
        # type: (str, str) -> Optional[Union[float, int]]
        """Convert a single input to the target unit."""
        user_input, input_unit = parser.parse_input(_input)
        user_input = converter.convert(user_input, input_unit, _target_unit)
        return user_input

    def convert_list_of_inputs(self, _input_list, _target_unit):
        # type: (Iterable[Any], str) -> List[Optional[Union[float, int]]]
        """Convert a list of inputs to the target unit."""
        user_input = []
        for val in _input_list:
            val, input_unit = parser.parse_input(val)
            val = converter.convert(val, input_unit, _target_unit)
            user_input.append(val)
        return user_input

    def run(self):
        # type: () -> Optional[Union[heating.PhHeatingSystem, heat_pumps.PhHeatPumpSystem]]
        """Build the new PH Heating/Cooling System object."""

        if not self.system_type:
            msg = "Set the '_system_type' to configure the user-inputs."
            self.IGH.warning(msg)
            return None

        # --- Figure out which type of system should be built
        try:
            heating_system_class = self.system_classes[self.system_type]
        except KeyError:
            raise Exception(
                "Error: Input Heating type: '{}' not supported by this GH-Component. Please only input: "
                "{}".format(self.system_type, self.valid_system_types)
            )

        # -- Build the new Heating system
        new_heating_system = heating_system_class()
        # -- Stable across recomputes, so an unchanged recompute equals a held copy.
        new_heating_system.identifier = str(uuid5(_SPACE_CONDITIONING_ID_NAMESPACE, self.IGH.component_solve_key()))
        for attr_name in dir(new_heating_system):
            if attr_name.startswith("_"):
                continue

            # -- Pull out the user-input-value for this attribute
            user_input = self.input_dict.get(attr_name, None)
            if is_blank(user_input):
                continue

            if attr_name in _MONTHLY_POINTS:
                check_monthly_points(attr_name, user_input)

            # -- Find the GH-Component's Input Node for the attribute so we can check the unit-conversion (if any)
            gh_compo_input = get_component_input_by_name(self.gh_component_input_group, attr_name)
            if gh_compo_input:
                target_unit = gh_compo_input.target_unit
            else:
                target_unit = None

            # -- Convert the attribute's user-input-value, if necessary
            if target_unit:
                if isinstance(user_input, (list, tuple, set)):
                    user_input = self.convert_list_of_inputs(user_input, target_unit)
                else:
                    user_input = self.convert_input(user_input, target_unit)

            if attr_name == "fuel" and heating_system_class in _BOILER_FUELS:
                user_input = boiler_fuel(heating_system_class, user_input)
            if attr_name in _HEAT_PUMP_PERFORMANCE:
                user_input = performance_value(attr_name, user_input)

            # -- Set the attribute value
            setattr(new_heating_system, attr_name, user_input)

        if isinstance(new_heating_system, heat_pumps.PhHeatPumpAnnual):
            self.match_performance_ratio_to_cop(new_heating_system)

        new_heating_system.percent_coverage = self.heating_percent_coverage
        new_heating_system.display_name = self.display_name

        # -- If its not a heat-pump with cooling, just return it.
        if isinstance(new_heating_system, heating.PhHeatingSystem):
            return new_heating_system

        # -- Set any cooling params if its a heat-pump
        for mode, input_name in _COOLING_INPUTS:
            if self.set_cooling_params(new_heating_system.cooling_params, mode, input_name):
                new_heating_system.cooling_params.percent_coverage = self.cooling_percent_coverage

        self.warn_cooling_without_dehumidification(new_heating_system)

        return new_heating_system

    def match_performance_ratio_to_cop(self, _system):
        # type: (heat_pumps.PhHeatPumpAnnual) -> None
        """Calculate the COP or the performance ratio from the other if only one is input. Raise if both contradict."""
        has_cop = self._input_or("annual_COP", None) is not None
        has_ratio = self._input_or("total_system_perf_ratio", None) is not None
        if has_cop and has_ratio:
            if not are_inverse(_system.annual_COP, _system.total_system_perf_ratio):
                raise ValueError(
                    "Error: the inputs 'annual_COP' ({}) and 'total_system_perf_ratio' ({}) do not agree. The ratio is "
                    "the inverse of the COP, here {:.3f}. Leave one of them blank to calculate it from the other.".format(
                        _system.annual_COP, _system.total_system_perf_ratio, 1.0 / _system.annual_COP
                    )
                )
        elif has_cop:
            _system.total_system_perf_ratio = 1.0 / _system.annual_COP
        elif has_ratio:
            _system.annual_COP = 1.0 / _system.total_system_perf_ratio

    def warn_cooling_without_dehumidification(self, _system):
        # type: (heat_pumps.PhHeatPumpSystem) -> None
        if _system.cooling_params.recirculation.used:
            if not _system.cooling_params.dehumidification.used:
                msg = (
                    "WARNING: The cooling system has recirculation-air but no dehumidification?"
                    "For WUFI-Passive projects, you should add dehumidification parameters in "
                    "order for the simulation results to work correctly. If you do not add "
                    "dehumidification parameters, certain output reports such as Monthly-Site-Energy "
                    "will have errors and will not print correctly."
                )
                self.IGH.warning(msg)
                print(msg)

    def set_cooling_params(self, _cooling_params, _mode, _input_name):
        # type: (heat_pumps.PhHeatPumpCoolingParams, str, str) -> bool
        """Give the heat pump its own copy of the settings connected for one cooling mode. False if none are."""
        user_input = self.input_dict.get(_input_name, None)
        if not user_input or user_input == "None":
            return False

        expected = type(getattr(_cooling_params, _mode))
        if not isinstance(user_input, expected):
            raise TypeError(
                "Error: '{}' needs a {}. Got: {}. Check the '_cooling_type' of the 'Create Cooling Params' "
                "component connected to it.".format(_input_name, expected.__name__, type(user_input).__name__)
            )
        # -- A copy, so two heat pumps fed by one component share nothing.
        setattr(_cooling_params, _mode, user_input.duplicate())
        return True
