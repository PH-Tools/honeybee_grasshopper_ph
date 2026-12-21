# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Create Ventilation System."""

from uuid import UUID, uuid4, uuid5

try:
    from typing import Any, List, Optional
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee_phhvac import ducting, ventilation
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_phhvac:\n\t{}".format(e))

try:
    from honeybee_ph_rhino import gh_io
    from honeybee_ph_rhino.gh_compo_io import ghio_validators
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from honeybee_ph_utils import input_tools
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_utils:\n\t{}".format(e))


# -- System identifiers derive from this namespace and the component's solve key. Its
# -- default Ventilator and ducts derive theirs from the system identifier.
_SYSTEM_ID_NAMESPACE = UUID("c3e57b19-2a84-4f6d-9b0e-7d1a5f3c8e62")


class GHCompo_CreateVentSystem(object):
    display_name = ghio_validators.HBName("display_name")

    def __init__(self, _display_name, _sys_type, _vent_unit, _supply_ducts, _exhaust_ducts, _IGH=None):
        # type: (str, int, ventilation.Ventilator, List[Optional[ducting.PhDuctElement]], List[Optional[ducting.PhDuctElement]], Optional[gh_io.IGH]) -> None
        """_IGH is optional, last, so saved canvases that call without it still run (new identifiers each solve)."""
        self.IGH = _IGH
        self.display_name = _display_name or "__unnamed_ventilator__"
        self.system_type = _sys_type
        self.vent_unit = _vent_unit
        self.supply_ducts = _supply_ducts
        self.exhaust_ducts = _exhaust_ducts

    @property
    def system_identifier(self):
        # type: () -> str
        """Stable across recomputes when the component passes its IGH."""
        if self.IGH is None:
            return str(uuid4())
        return str(uuid5(_SYSTEM_ID_NAMESPACE, self.IGH.component_solve_key()))

    @property
    def supply_ducts(self):
        # type: () -> List[ducting.PhDuctElement]
        return self._supply_ducts or [
            ducting.PhDuctElement.default_supply_duct(_display_name="{}_supply".format(self.display_name))
        ]

    @supply_ducts.setter
    def supply_ducts(self, _input):
        # type: (List[Optional[ducting.PhDuctElement]]) -> None
        self._supply_ducts = [d for d in _input if d is not None]

    @property
    def exhaust_ducts(self):
        # type: () -> List[ducting.PhDuctElement]
        return self._exhaust_ducts or [
            ducting.PhDuctElement.default_exhaust_duct(_display_name="{}_exhaust".format(self.display_name))
        ]

    @exhaust_ducts.setter
    def exhaust_ducts(self, _input):
        # type: (List[Optional[ducting.PhDuctElement]]) -> None
        self._exhaust_ducts = [d for d in _input if d is not None]

    @property
    def system_type(self):
        # type: () -> int
        return self._system_type

    @system_type.setter
    def system_type(self, _in):
        input_int = input_tools.input_to_int(_in)
        self._system_type = input_int or 1

    def _default(self, _obj, _name, _system_id):
        # type: (Any, str, str) -> Any
        """Give a default Ventilator or duct made here identifiers derived from the system's."""
        _obj.identifier = str(uuid5(_SYSTEM_ID_NAMESPACE, "{}:{}".format(_system_id, _name)))
        if isinstance(_obj, ducting.PhDuctElement):
            segments = _obj.segments
            _obj.clear_segments()
            for i, segment in enumerate(segments):
                segment.identifier = str(uuid5(_SYSTEM_ID_NAMESPACE, "{}:{}:{}".format(_system_id, _name, i)))
                segment.display_name = segment.identifier
                _obj.add_segment(segment)
        return _obj

    def run(self):
        # type: () -> ventilation.PhVentilationSystem
        vent_system_ = ventilation.PhVentilationSystem()
        vent_system_.identifier = self.system_identifier
        system_id = vent_system_.identifier

        vent_system_.display_name = self.display_name or vent_system_.display_name
        vent_system_.sys_type = self.system_type
        # -- The system owns copies of its Ventilator and ducts, so the inputs stay unchanged.
        if self.vent_unit:
            vent_system_.ventilation_unit = self.vent_unit.duplicate()
        else:
            vent_system_.ventilation_unit = self._default(ventilation.Ventilator(), "ventilator", system_id)
        vent_system_.supply_ducting = [d.duplicate() for d in self._supply_ducts] or [
            self._default(self.supply_ducts[0], "supply", system_id)
        ]
        vent_system_.exhaust_ducting = [d.duplicate() for d in self._exhaust_ducts] or [
            self._default(self.exhaust_ducts[0], "exhaust", system_id)
        ]

        return vent_system_
