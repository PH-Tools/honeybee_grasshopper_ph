# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""The checks on the COP and the performance ratio inputs of the heat pump components."""

try:
    from typing import Any, Optional, Tuple
except ImportError:
    pass  # IronPython 2.7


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


def are_inverse(_cop, _ratio):
    # type: (float, float) -> bool
    """True if the ratio is within 0.005 of 1/COP, or the COP is within 0.05 of 1/ratio.

    That is the most that rounding a ratio to 2 decimals, or a COP to 1 decimal, can change it.
    """
    tolerance = 1e-9  # -- So that a value exactly halfway, such as 0.13 for a COP of 8, agrees
    return abs(1.0 / _cop - _ratio) <= 0.005 + tolerance or abs(1.0 / _ratio - _cop) <= 0.05 + tolerance


def _is_blank(_input):
    # type: (Any) -> bool
    """True for a missing input. Grasshopper passes a null item on as the text 'None'."""
    return _input is None or str(_input).strip().lower() in ("", "none")


def match_cop_and_ratio(_cop, _ratio):
    # type: (Any, Any) -> Tuple[Optional[float], Optional[float]]
    """Return the 'annual_COP' and the 'total_system_perf_ratio'. A blank one is the inverse of the other.

    Both are None if neither is input. Raise ValueError if both are input and contradict each other.
    """
    cop = None if _is_blank(_cop) else performance_value("annual_COP", _cop)
    ratio = None if _is_blank(_ratio) else performance_value("total_system_perf_ratio", _ratio)

    if cop is None and ratio is None:
        return None, None
    if ratio is None:
        return cop, 1.0 / cop
    if cop is None:
        return 1.0 / ratio, ratio
    if not are_inverse(cop, ratio):
        raise ValueError(
            "Error: the inputs 'annual_COP' ({}) and 'total_system_perf_ratio' ({}) do not agree. The ratio is "
            "the inverse of the COP, here {:.3f}. Leave one of them blank to calculate it from the other.".format(
                cop, ratio, 1.0 / cop
            )
        )
    return cop, ratio
