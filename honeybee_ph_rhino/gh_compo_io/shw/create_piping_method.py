# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Create SHW Piping Method."""

try:
    from typing import Any, Dict, Optional
except ImportError:
    pass  # IronPython 2.7

try:
    from GhPython import Component  # type: ignore
    from Grasshopper.Kernel.Parameters import Hints  # type: ignore
except:
    pass  # outside Grasshopper

try:
    from honeybee_phhvac import hot_water_piping_method as hwpm
    from honeybee_phhvac.hot_water_piping import PhHvacPipeMaterial
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))

try:
    from honeybee_ph_rhino import gh_io
    from honeybee_ph_rhino.gh_compo_io import ghio_validators
    from honeybee_ph_rhino.gh_io import ComponentInput
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))


# -----------------------------------------------------------------------------
# -- Functions for configuring the GH Component input nodes.
# -- Inputs which take units or a "1-Name" selection use a Str hint: a number hint would refuse the text.

# -- A wire stays on its node when the method changes, and is then read as that method's input. So the nodes are
# -- ordered to refuse a value left from another method: a pipe material must never become a fixture type.

inputs_individual_pipes = {
    1: ComponentInput(
        _name="pipe_diameter",
        _description='(str) Optional. The nominal pipe diameter, with units as a decimal (ie: "0.5 in"). '
        "A number without units is in millimeters. "
        "Leave blank to use the piping which is connected to the SHW System.",
        _type_hint=Component.NewStrHint(),
    ),
    2: ComponentInput(
        _name="length",
        _description="(str) Optional. The sum of the pipe lengths from the hot water source to each tap, "
        'with units (ie: "120 ft"). A number without units is in meters. '
        "This is the total for all the SHW Systems in the Building Segment. "
        "Leave blank to use the piping which is connected to the SHW System.",
        _type_hint=Component.NewStrHint(),
    ),
}

inputs_simplified_calculator = {
    1: ComponentInput(
        _name="pipe_diameter",
        _description='(str) The nominal pipe diameter, with units as a decimal (ie: "0.5 in"). '
        "A number without units is in millimeters. Default: 25.4 mm (1 in).",
        _type_hint=Component.NewStrHint(),
    ),
    2: ComponentInput(
        _name="pipe_material",
        _description="(str) The pipe material. Default: 2-COPPER_L. Input either -\n{}".format(
            "\n".join(PhHvacPipeMaterial.allowed)
        ),
        _type_hint=Component.NewStrHint(),
    ),
    3: ComponentInput(
        _name="num_bathrooms",
        _description="(int) The number of bathrooms. Default: 1.",
        _type_hint=Hints.GH_IntegerHint_CS(),
    ),
}

inputs_calculator = {
    1: ComponentInput(
        _name="fixture_effectiveness",
        _description="(str) The type of hot water fixtures. Default: 2-LOW_FLOW. Input either -\n"
        "1-STANDARD_FLOW (effectiveness = 1.0)\n"
        "2-LOW_FLOW (effectiveness = 0.95)\n"
        "3-USER_DEFINED (set the 'fixture_effectiveness_value')",
        _type_hint=Component.NewStrHint(),
    ),
    2: ComponentInput(
        _name="fixture_effectiveness_value",
        _description="(float) The fixture effectiveness, from 0.0 to 1.0. "
        "Only used when the 'fixture_effectiveness' is 3-USER_DEFINED.",
        _type_hint=Component.NewFloatHint(),
    ),
    3: ComponentInput(
        _name="all_pipes_insulated",
        _description="(bool) Are all of the hot water pipes insulated? Default: True.",
        _type_hint=Hints.GH_BooleanHint_CS(),
    ),
    4: ComponentInput(
        _name="units_or_floors",
        _description="(str) Where the count of units or floors comes from. Default: 2-USER_DEFINED. Input either -\n"
        "1-PH_CASE (the count in the PH case settings)\n"
        "2-USER_DEFINED (the count on each of the Trunk pipes)",
        _type_hint=Component.NewStrHint(),
    ),
}

input_groups = {
    1: inputs_individual_pipes,
    2: inputs_simplified_calculator,
    3: inputs_calculator,
    4: inputs_calculator,
}

valid_methods = [
    "1-Simplified individual pipes",
    "2-Simplified hot water piping calculator",
    "3-Hot water piping calculator (unit method)",
    "4-Hot water piping calculator (floor method)",
]

# -- The nominal sizes in WUFI-Passive and METr go from 3/8 in (9.525 mm) to 2 in (50.8 mm). A smaller number
# -- without units is inches, or one of the size numbers (1-8) which the 'HBPH - SHW Pipe Diameter' list gives.
_SMALLEST_DIAMETER_MM = 9.5
_LARGEST_DIAMETER_MM = 50.9


def _is_blank(_value):
    # type: (Any) -> bool
    """True for a missing input. Grasshopper passes a null item on as the text 'None'. 0 and False are values."""
    return _value is None or str(_value).strip().lower() in ("", "none")


def get_method_number(_method):
    # type: (Any) -> Optional[int]
    """Return the method number (1-4), or None if there is no input. Raise ValueError on any other input."""
    if _is_blank(_method):
        return None

    # -- The number alone, or at the start of one of the 'valid_methods'
    number_text = str(_method).split("-")[0].strip()
    for number in input_groups:
        if number_text in (str(number), str(float(number))):
            return number

    raise ValueError(
        "Error: Piping method '{}' is not supported. Please input one of:\n{}".format(_method, "\n".join(valid_methods))
    )


def get_component_inputs(_method):
    # type: (Any) -> Dict[int, ComponentInput]
    """Select the component input-node group for the method. No method has no inputs."""
    return input_groups.get(get_method_number(_method), {})


# -----------------------------------------------------------------------------
# -- Component Interface


class GHCompo_CreateSHWPipingMethod(object):
    """Create the hot water piping calculation method for an SHW System."""

    def __init__(self, _IGH, _method, _input_dict):
        # type: (gh_io.IGH, Any, Dict[str, Any]) -> None
        self.IGH = _IGH
        self.method = _method
        self.input_dict = _input_dict

    def _get(self, _name):
        # type: (str) -> Any
        """Return the user's input value, or None if it is missing."""
        value = self.input_dict.get(_name, None)
        return None if _is_blank(value) else value

    def _set_individual_pipes(self, _method):
        # type: (hwpm.PhHwPipingMethodIndividualPipes) -> None
        _method.length_m = ghio_validators.UnitM("length").validate("length", self._get("length"), None)
        _method.pipe_diameter_mm = self._pipe_diameter_mm()

    def _set_simplified_calculator(self, _method):
        # type: (hwpm.PhHwPipingMethodSimplifiedCalculator) -> None
        if self._get("pipe_material") is not None:
            _method.pipe_material.value = self._selection("pipe_material")
        if self._get("pipe_diameter") is not None:
            _method.pipe_diameter_mm = self._pipe_diameter_mm()
            if not _SMALLEST_DIAMETER_MM <= _method.pipe_diameter_mm <= _LARGEST_DIAMETER_MM:
                self.IGH.warning(
                    "The 'pipe_diameter' of {} is outside the sizes in WUFI-Passive and METr (3/8 in to 2 in). "
                    "It will be exported as the nearest one.".format(self._get("pipe_diameter"))
                )
        if self._get("num_bathrooms") is not None:
            _method.num_bathrooms = self._get("num_bathrooms")

    def _set_calculator(self, _method):
        # type: (hwpm.PhHwPipingMethodCalculator) -> None
        if self._get("fixture_effectiveness") is not None:
            _method.fixture_effectiveness.value = self._selection("fixture_effectiveness")

        user_value = self._get("fixture_effectiveness_value")
        if _method.fixture_effectiveness.number == 3:
            if user_value is None:
                raise ValueError(
                    "Error: 'fixture_effectiveness' is 3-USER_DEFINED. "
                    "Set the 'fixture_effectiveness_value' (0.0 to 1.0)."
                )
            _method.fixture_effectiveness_value = user_value
        elif user_value is not None:
            self.IGH.warning(
                "The 'fixture_effectiveness_value' of {} is not used: the 'fixture_effectiveness' is {}. "
                "Set it to 3-USER_DEFINED to use the value.".format(user_value, _method.fixture_effectiveness.value)
            )

        insulated = self._get("all_pipes_insulated")
        if insulated is not None:
            if isinstance(insulated, (int, float)) and insulated not in (0, 1):
                raise ValueError("Error: 'all_pipes_insulated' must be True or False. Got: {}".format(insulated))
            _method.all_pipes_insulated = ghio_validators.Boolean("all_pipes_insulated").validate(
                "all_pipes_insulated", insulated, None
            )
        if self._get("units_or_floors") is not None:
            _method.units_or_floors.value = self._selection("units_or_floors")

    def _pipe_diameter_mm(self):
        # type: () -> Optional[float]
        value = self._get("pipe_diameter")
        try:
            is_too_small = value is not None and float(value) < _SMALLEST_DIAMETER_MM
        except ValueError:
            is_too_small = False  # -- The input has units

        if is_too_small:
            raise ValueError(
                "Error: a 'pipe_diameter' of {} mm is too small. Input the size with its units, ie: '0.5 in'. "
                "Note that the 'HBPH - SHW Pipe Diameter' list gives a size number, not a diameter.".format(value)
            )
        return ghio_validators.UnitMM("pipe_diameter").validate("pipe_diameter", value, None)

    def _selection(self, _name):
        # type: (str) -> Any
        """Return a selection as the enum takes it: its number, or the text if it does not start with one."""
        value = self._get(_name)
        number_text = str(value).split("-")[0].strip()
        return number_text if number_text.isdigit() else value

    def run(self):
        # type: () -> Optional[hwpm._PhHwPipingMethodBase]
        number = get_method_number(self.method)
        if number is None:
            self.IGH.warning(
                "Set the '_method' to configure the user-inputs. Input one of:\n{}".format("\n".join(valid_methods))
            )
            return None

        piping_method_ = hwpm.PhHwPipingMethodBuilder.from_calc_method(number)
        if number == 1:
            self._set_individual_pipes(piping_method_)
        elif number == 2:
            self._set_simplified_calculator(piping_method_)
        else:
            self._set_calculator(piping_method_)

        return piping_method_
