# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""The check on the pipe diameter inputs of the SHW components."""

try:
    from typing import Any, List, Optional, Tuple
except ImportError:
    pass  # IronPython 2.7

try:
    from ph_units import parser
except ImportError as e:
    raise ImportError("\nFailed to import ph-units:\n\t{}".format(e))

try:
    from honeybee_ph_rhino import gh_io
    from honeybee_ph_rhino.gh_compo_io import ghio_validators
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))


# -- The sizes in WUFI-Passive and METr, and in the 'HBPH - SHW Pipe Diameter' list: (label, inches).
# -- A copy of 'PhxHotWaterPipingInchDiameterType' in PHX, which can not be imported in Rhino.
LISTED_SIZES = (
    ("3/8 in", 0.375),
    ("1/2 in", 0.5),
    ("5/8 in", 0.625),
    ("3/4 in", 0.75),
    ("1 in", 1.0),
    ("1-1/4 in", 1.25),
    ("1-1/2 in", 1.5),
    ("2 in", 2.0),
)
MM_PER_INCH = 25.4

# -- A listed size which is rounded to 0.1 mm is still that size (ie: 15.9 mm for 5/8 in)
TOLERANCE_MM = 0.06

# -- As 'PIPE_SIZE_TIE_TOLERANCE_INCH' in PHX
HALFWAY_TOLERANCE_INCH = 0.001 / MM_PER_INCH

# -- A smaller number without units is not millimeters. It is inches, meters, or one of the size
# -- numbers (1-8) which the 'HBPH - SHW Pipe Diameter' list gave before it gave diameters.
SMALLEST_WITHOUT_UNITS = 9.5


def nearest_listed_size(_diameter_mm):
    # type: (float) -> Tuple[str, float]
    """Return the label and the diameter (mm) of the nearest listed size.

    Halfway between two sizes (ie: 7/8 in), return the smaller one, as the WUFI-Passive and METr exports do.
    The comparison is the one in 'PhxHotWaterPipingInchDiameterType.nearest_key', in inches, so that they always agree.
    """
    diameter_inches = _diameter_mm / MM_PER_INCH
    nearest_label, nearest_inches = LISTED_SIZES[0]
    for label, inches in LISTED_SIZES[1:]:  # -- In order, smallest first
        if abs(inches - diameter_inches) < abs(nearest_inches - diameter_inches) - HALFWAY_TOLERANCE_INCH:
            nearest_label, nearest_inches = label, inches
    return nearest_label, nearest_inches * MM_PER_INCH


def _is_small_number_without_units(_value):
    # type: (Any) -> bool
    text = str(_value)
    try:
        return float(text) < SMALLEST_WITHOUT_UNITS  # -- Before the parser, which reads '1e-05' as '1' and 'E-05'
    except ValueError:
        pass

    number, units = parser.parse_input(text)
    try:
        return not units and float(number) < SMALLEST_WITHOUT_UNITS
    except ValueError:
        return False  # -- Not a number: UnitMM refuses it


def pipe_diameters_mm(_values):
    # type: (List[Any]) -> List[Optional[float]]
    """Convert a component's pipe diameters to millimeters. A number without units is in millimeters.

    Raise a ValueError which names every small number without units, or if a diameter is not more than 0.
    """
    refused = []  # type: List[str]
    for value in _values:
        if value is not None and _is_small_number_without_units(value) and str(value) not in refused:
            refused.append(str(value))
    if refused:
        raise ValueError(
            "Error: a pipe diameter of {} is too small to be in millimeters. Input the size with its units, "
            "for example '12.7 mm' or '0.5 in'. If it came from an older 'HBPH - SHW Pipe Diameter' list, "
            "replace the list.".format(", ".join(refused))
        )

    validator = ghio_validators.UnitMM("pipe_diameter")
    diameters_mm = [validator.validate("pipe_diameter", value, None) for value in _values]
    for value, diameter_mm in zip(_values, diameters_mm):
        if diameter_mm is not None and diameter_mm <= 0:
            raise ValueError("Error: a pipe diameter must be more than 0. Got: {}".format(value))
    return diameters_mm


def check_pipe_diameters(_IGH, _values, _exports_listed_size=True):
    # type: (gh_io.IGH, List[Any], bool) -> List[Optional[float]]
    """Convert a component's pipe diameters to millimeters, and warn once about each size which is not listed.

    Arguments:
    ----------
        * _IGH (gh_io.IGH): The Grasshopper Interface, for the warnings.
        * _values (List[Any]): The user's input for each pipe.
        * _exports_listed_size (bool): True if WUFI-Passive and METr take a listed size for these pipes.
            False if they do not get the size.

    Returns:
    --------
        * (List[Optional[float]]): The diameter of each pipe (mm), as given. Never the nearest listed size.
    """
    diameters_mm = pipe_diameters_mm(_values)

    warnings = []  # type: List[str]
    for diameter_mm in diameters_mm:
        if diameter_mm is None:
            continue
        nearest_label, nearest_mm = nearest_listed_size(diameter_mm)
        if abs(nearest_mm - diameter_mm) <= TOLERANCE_MM:
            continue
        message = "A pipe diameter of {:g} mm is not on the 'HBPH - SHW Pipe Diameter' list. ".format(diameter_mm)
        if _exports_listed_size:
            message += "The model keeps it, but WUFI-Passive and METr will get the nearest size: {} ({:g} mm)."
        else:
            message += "The model keeps it. The nearest size on the list is {} ({:g} mm)."
        message = message.format(nearest_label, nearest_mm)
        if message not in warnings:
            warnings.append(message)

    for message in warnings:
        _IGH.warning(message)

    return diameters_mm
