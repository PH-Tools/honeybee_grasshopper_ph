# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Set Model Project Data."""

import math

try:
    from typing import Any, Optional
except ImportError:
    pass  # IronPython 2.7

try:
    _STR_TYPES = (basestring,)  # type: ignore
except NameError:
    _STR_TYPES = (str,)

try:
    from honeybee import model
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_ph.team import ProjectTeam, ProjectTeamMember
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph:\n\t{}".format(e))

try:
    from honeybee_ph_rhino import gh_io
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))


class GHCompo_SetProjectData(object):
    def __init__(
        self,
        _IGH,
        _customer,
        _building,
        _owner,
        _designer,
        _model,
        _project_name=None,
        _year_constructed=None,
        _owner_is_client=None,
        *args,
        **kwargs
    ):
        # type: (gh_io.IGH, Optional[ProjectTeamMember], Optional[ProjectTeamMember], Optional[ProjectTeamMember], Optional[ProjectTeamMember], Optional[model.Model], Optional[str], Optional[int], Optional[bool], *Any, **Any) -> None
        self.IGH = _IGH
        self.customer = _customer
        self.building = _building
        self.owner = _owner
        self.designer = _designer
        self.model = _model
        self._has_project_name = False
        self.project_name = _project_name
        self.year_constructed = _year_constructed
        self.owner_is_client = _owner_is_client

    @property
    def project_name(self):
        # type: () -> Optional[str]
        return self._project_name

    @project_name.setter
    def project_name(self, _value):
        # type: (Any) -> None
        self._has_project_name = _value is not None
        self._project_name = self._parse_project_name(_value)

    @property
    def year_constructed(self):
        # type: () -> Optional[int]
        return self._year_constructed

    @year_constructed.setter
    def year_constructed(self, _value):
        # type: (Any) -> None
        self._year_constructed = self._parse_year_constructed(_value)

    @property
    def owner_is_client(self):
        # type: () -> Optional[bool]
        return self._owner_is_client

    @owner_is_client.setter
    def owner_is_client(self, _value):
        # type: (Any) -> None
        self._owner_is_client = self._parse_owner_is_client(_value)

    @staticmethod
    def _parse_project_name(_value):
        # type: (Any) -> Optional[str]
        if _value is None:
            return None
        cleaned = (_value if isinstance(_value, _STR_TYPES) else str(_value)).strip()
        return cleaned or None

    @staticmethod
    def _parse_year_constructed(_value):
        # type: (Any) -> Optional[int]
        if _value is None:
            return None
        if isinstance(_value, bool):
            raise ValueError(
                "Error: input '{}' of type '{}' is not allowed for 'year_constructed'. "
                "Supply a non-negative integer year (or 0 when unknown).".format(_value, type(_value))
            )
        if isinstance(_value, float):
            if math.isnan(_value) or math.isinf(_value) or not _value.is_integer():
                raise ValueError(
                    "Error: input '{}' is not a whole year for 'year_constructed'. "
                    "Supply a non-negative integer year (or 0 when unknown).".format(_value)
                )
            year = int(_value)
        else:
            raw = _value.strip() if isinstance(_value, _STR_TYPES) else _value
            try:
                year = int(raw)
            except (TypeError, ValueError):
                raise ValueError(
                    "Error: input '{}' of type '{}' is not allowed for 'year_constructed'. "
                    "Supply a non-negative integer year (or 0 when unknown).".format(_value, type(_value))
                )
        if year < 0:
            raise ValueError("Error: input for 'year_constructed' cannot be negative.")
        return year

    @staticmethod
    def _parse_owner_is_client(_value):
        # type: (Any) -> Optional[bool]
        if _value is None:
            return None
        if isinstance(_value, bool):
            return _value
        if isinstance(_value, (int, float)):
            if isinstance(_value, float) and (math.isnan(_value) or math.isinf(_value)):
                raise ValueError("Error: input for 'owner_is_client' must be a boolean value.")
            return bool(_value)
        if isinstance(_value, _STR_TYPES):
            cleaned = _value.strip().lower()
            if cleaned in ("true", "yes", "y", "on", "1"):
                return True
            if cleaned in ("false", "no", "n", "off", "0"):
                return False
        raise ValueError("Error: input for 'owner_is_client' must be a boolean value.")

    def run(self):
        # type: () -> Optional[model.Model]
        if not self.model:
            return None

        # -- Duplicate the existing team so upstream fields (project_name,
        # -- year_constructed, owner_is_client, base metadata, etc.) are preserved
        existing_team = self.model.properties.ph.team  # type: ProjectTeam # type: ignore
        new_team = existing_team.duplicate()
        if self.customer:
            new_team.customer = self.customer.duplicate()
        if self.building:
            new_team.building = self.building.duplicate()
        if self.owner:
            new_team.owner = self.owner.duplicate()
        if self.designer:
            new_team.designer = self.designer.duplicate()
        if self._has_project_name:
            new_team.project_name = self.project_name
        if self.year_constructed is not None:
            new_team.year_constructed = self.year_constructed
        if self.owner_is_client is not None:
            new_team.owner_is_client = self.owner_is_client

        # -- Set the HB-model's Team
        model_ = self.model.duplicate()  # type: model.Model # type: ignore
        model_.properties.ph.team = new_team

        return model_
