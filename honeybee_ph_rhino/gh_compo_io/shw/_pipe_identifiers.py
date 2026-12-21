# -*- Python Version: 2.7 -*-
# -*- coding: utf-8 -*-

"""Stable identifiers for the hot water pipes the SHW pipe components build."""

from uuid import UUID, uuid5

try:
    from typing import Any
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee_phhvac import hot_water_piping
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))

# -- Pipe identifiers derive from this namespace, the component's solve key and the pipe's place
# -- in that solve, so an unchanged recompute equals a held copy.
_PIPE_ID_NAMESPACE = UUID("2c7e9a41-b6d3-4f18-a05e-8d4b1f63c927")


def pipe_identifier(_IGH, _key):
    # type: (Any, str) -> str
    """Return the identifier for the pipe at _key (such as 'fixture:0') in this solve of the component."""
    return str(uuid5(_PIPE_ID_NAMESPACE, "{}:{}".format(_IGH.component_solve_key(), _key)))


def _geometry_key(_segment):
    # type: (hot_water_piping.PhHvacPipeSegment) -> tuple
    p, v = _segment.geometry.p, _segment.geometry.v
    return (p.x, p.y, p.z, v.x, v.y, v.z)


def name_pipe_element(_element, _IGH, _key):
    # type: (hot_water_piping.PhHvacPipeElement, Any, str) -> hot_water_piping.PhHvacPipeElement
    """Give a Pipe Element and each of its segments identifiers derived from the solve and _key.

    A name left at its random default (the old identifier) becomes the new identifier.
    """
    if _element.display_name == _element.identifier:
        _element.display_name = pipe_identifier(_IGH, _key)
    _element.identifier = pipe_identifier(_IGH, _key)
    # -- In geometry order: IronPython 2.7 dicts (which hold the segments) have no stable order.
    segments = sorted(_element.segments, key=_geometry_key)
    _element.clear_segments()
    for j, segment in enumerate(segments):
        segment.identifier = pipe_identifier(_IGH, "{}:segment:{}".format(_key, j))
        segment.display_name = segment.identifier  # -- Not the random default
        _element.add_segment(segment)
    return _element
