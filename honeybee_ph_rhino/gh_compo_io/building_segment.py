# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Bldg Segment."""

from binascii import hexlify
from uuid import UUID, uuid5

try:
    from typing import Any, List, Optional, Tuple
except ImportError:
    pass  # IronPython 2.7

try:
    from honeybee import room
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_ph import phi, phius, site
    from honeybee_ph.bldg_segment import (
        BldgSegment,
        PhVentilationSummerBypassMode,
        PhWindExposureType,
        SetPoints,
        SummerVentilation,
    )
    from honeybee_ph.properties.room import RoomPhProperties
    from honeybee_ph.thermal_bridge_collection import ThermalBridgeCollection
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph:\n\t{}".format(e))

try:
    from honeybee_energy_ph.dwellings import group_rooms_by_dwelling
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_energy_ph:\n\t{}".format(e))

try:
    from honeybee_ph_standards.sourcefactors import factors, phius_CO2_factors, phius_source_energy_factors
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_standards:\n\t{}".format(e))

try:
    from honeybee_ph_rhino import gh_io
    from honeybee_ph_rhino.gh_compo_io import ghio_validators
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from honeybee_ph_utils.input_tools import input_to_int
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_utils:\n\t{}".format(e))


# -- Never change: a segment's identifier is derived from this and the component's solve key.
_SEGMENT_ID_NAMESPACE = UUID("8b3f0c52-6a3e-4d0e-9f7a-2c1d5e4b9a60")


class _SetPoints(object):
    """Temp holder to collect and clean SetPoint user-inputs"""

    winter = ghio_validators.UnitDegreeC("winter", default=20.0)
    summer = ghio_validators.UnitDegreeC("summer", default=25.0)
    mechanical_cooling = ghio_validators.Boolean("mechanical_cooling", default=False)

    def __init__(self, _winter, _summer, _mechanical_cooling):
        # type: (str, str, bool) -> None
        self.winter = _winter
        self.summer = _summer
        self.mechanical_cooling = _mechanical_cooling

    def __str__(self):
        return "{}()".format(self.__class__.__name__)

    def __repr__(self):
        return str(self)

    def ToString(self):
        return str(self)


class GHCompo_BuildingSegment(object):
    _allowed_fuels = list(
        set(list(phius_source_energy_factors.factors_2021.keys()) + list(phius_CO2_factors.factors_2021.keys()))
    )
    _display_name = ghio_validators.HBName("display_name")
    num_floor_levels = ghio_validators.IntegerNonZero("num_floor_levels", default=1)
    num_dwelling_units = ghio_validators.IntegerNonZero("num_dwelling_units", default=1)
    site = ghio_validators.NotNone("site")
    phius_certification = ghio_validators.NotNone("phius_certification")
    phi_certification = ghio_validators.NotNone("phi_certification")
    mech_room_temp = ghio_validators.UnitDegreeC("mech_room_temp", default=20.0)
    is_certified = ghio_validators.Boolean("is_certified", default=True)

    def __init__(
        self,
        _IGH,
        _segment_name,
        _num_floor_levels,
        _num_dwelling_units,
        _site,
        _source_energy_factors,
        _co2_factors,
        _phius_certification,
        _phi_certification,
        _winter_set_temp,
        _summer_set_temp,
        _mech_room_temp,
        _hb_rooms,
        _non_combustible_materials=False,
        _summer_ventilation_=None,
        _wind_exposure_type="1",
        _mechanical_cooling=False,
        _is_certified=True,
        *args,
        **kwargs
    ):
        # type: (gh_io.IGH, str, int, int, site.Site, List, List, phius.PhiusCertification, phi.PhiCertification, str, str, str, List[room.Room], bool, str | None | SummerVentilation, str, bool, Optional[bool], *Any, **Any) -> None
        self.IGH = _IGH
        self._display_name = _segment_name or "_unnamed_bldg_segment_"
        self.num_floor_levels = _num_floor_levels
        self.num_dwelling_units = _num_dwelling_units
        self.site = _site or site.Site()
        self.phius_certification = _phius_certification or phius.PhiusCertification()
        self.phi_certification = _phi_certification or phi.PhiCertification()
        self.hb_rooms = _hb_rooms
        self.set_points = _SetPoints(_winter_set_temp, _summer_set_temp, _mechanical_cooling)
        self.mech_room_temp = _mech_room_temp
        self.non_combustible_materials = _non_combustible_materials or False
        self.is_certified = _is_certified

        # --------------------------------------------------------------------------------------------------------------
        # -- Sort out the fuel factors and any inputs
        self._source_energy_factors = factors.FactorCollection(
            "Source_Energy", self._default_phius_source_energy_factors
        )
        self._co2e_factors = factors.FactorCollection("CO2", self._default_phius_CO2_factors)

        for factor in (
            factors.build_factors_from_library(phius_source_energy_factors.factors_2024) + _source_energy_factors
        ):
            self.source_energy_factors.add_factor(factor)
        for factor in factors.build_factors_from_library(phius_CO2_factors.factors_2024) + _co2_factors:
            self.co2e_factors.add_factor(factor)

        self.co2e_factors.validate_fuel_types(self._allowed_fuels)
        self.wind_exposure_type = _wind_exposure_type or "1"

        # --------------------------------------------------------------------------------------------------------------
        # -- Handle older API for summer-ventilation and hrv-bypass mode
        if isinstance(_summer_ventilation_, int) or isinstance(_summer_ventilation_, str):
            self.summer_ventilation = SummerVentilation()
            self.summer_ventilation.summer_bypass_mode = PhVentilationSummerBypassMode(
                input_to_int(_summer_ventilation_) or 4
            )
        elif _summer_ventilation_ is not None:
            self.summer_ventilation = _summer_ventilation_
        else:
            self.summer_ventilation = SummerVentilation()

    @property
    def source_energy_factors(self):
        return self._source_energy_factors

    @source_energy_factors.setter
    def source_energy_factors(self, _input_list):
        # type: (List[factors.Factor]) -> None
        for factor in _input_list:
            self._source_energy_factors.add_factor(factor)

    @property
    def co2e_factors(self):
        return self._co2e_factors

    @co2e_factors.setter
    def co2e_factors(self, _input_list):
        # type: (List[factors.Factor]) -> None
        for factor in _input_list:
            self._co2e_factors.add_factor(factor)

    @property
    def _default_phius_source_energy_factors(self):
        # type: () -> List[factors.Factor]
        """Return a list of default source-energy factors."""
        return factors.build_factors_from_library(phius_source_energy_factors.factors_2021)

    @property
    def _default_phius_CO2_factors(self):
        # type: () -> List[factors.Factor]
        return factors.build_factors_from_library(phius_CO2_factors.factors_2021)

    @property
    def wind_exposure_type(self):
        # type: () -> PhWindExposureType
        return self._wind_exposure_type

    @wind_exposure_type.setter
    def wind_exposure_type(self, _input):
        # type: (str) -> None
        self._wind_exposure_type = PhWindExposureType(input_to_int(_input) or 1)

    def _create_hbph_set_points(self):
        # type: () -> SetPoints
        """Return a new HBPH SetPoints object with attributes from user input."""
        obj = SetPoints()
        obj.winter = self.set_points.winter
        obj.summer = self.set_points.summer
        obj.mechanical_cooling = self.set_points.mechanical_cooling
        return obj

    def _create_bldg_segment(self):
        # type: () -> BldgSegment
        """Returns a new HBPH BldgSegment object with attribute values set."""

        obj = BldgSegment()
        obj.display_name = self._display_name
        obj.num_floor_levels = self.num_floor_levels
        obj.num_dwelling_units = self.num_dwelling_units
        obj.site = self.site
        obj.source_energy_factors = self.source_energy_factors
        obj.co2e_factors = self.co2e_factors
        obj.phius_certification = self.phius_certification
        obj.phi_certification = self.phi_certification
        obj.set_points = self._create_hbph_set_points()
        obj.mech_room_temp = self.mech_room_temp
        obj.non_combustible_materials = self.non_combustible_materials
        obj.wind_exposure_type = self.wind_exposure_type
        obj.summer_ventilation = self.summer_ventilation
        obj.is_certified = self.is_certified

        return obj

    def _check_each_room_given_once(self, _rooms):
        # type: (List[room.Room]) -> None
        """Raise if an HB Room identifier repeats: its copies would reach the HB Model as two HB Rooms."""
        seen = set()
        repeated = []
        for rm in _rooms:
            if rm.identifier in seen and rm.identifier not in repeated:
                repeated.append(rm.identifier)
            seen.add(rm.identifier)
        if repeated:
            raise ValueError(
                "Each HB Room can join a Building Segment once, but these HB Rooms are input more than once: "
                "{}. Remove the repeats, or give copies of an HB Room their own prefix (HB Move).".format(
                    ", ".join("'{}'".format(r) for r in repeated)
                )
            )

    def _check_each_dwelling_has_its_appliances(self, _rooms):
        # type: (List[room.Room]) -> None
        """Warn about a dwelling whose appliances are on one of its HB Rooms outside this Building Segment.

        One HB Room holds the PH-Equipment of its whole dwelling, and each of the others has only a share of the
        watts (see 'get_room_for_ph_equipment'). PHX exports each certified Building Segment on its own.
        """
        if not self.is_certified:
            return

        for room_group in group_rooms_by_dwelling(_rooms):
            loads = [ld for rm in room_group for ld in rm.properties.energy.process_loads]  # type: ignore
            names = set(ld.display_name for ld in loads if ld.end_use_category == "HBPH_Process")
            missing = names - set(ld.display_name for ld in loads if ld.properties.ph.ph_equipment)
            if not missing:
                continue

            msg = (
                "The appliances ({}) of the dwelling with HB Rooms: {} are on one of its HB Rooms outside this "
                "Building Segment, so WUFI-Passive, METr and PHPP will not get them here. Use this component BEFORE "
                "the one that adds the appliances, such as 'Set Residential Program'.".format(
                    ", ".join(sorted(missing)), ", ".join("'{}'".format(rm.display_name) for rm in room_group)
                )
            )
            print(msg)
            self.IGH.warning(msg)

    def _segment_identifier(self, _rooms):
        # type: (List[room.Room]) -> str
        """Name the segment by this component's solve (document, instance, iteration) and its HB Rooms' names.

        Names, not identifiers: HB Room components make new identifiers on every recompute,
        but keep the names, so a held, stale group still meets its recompute under one identifier.
        """
        # -- Hex-encode each name so any text, separators and non-ASCII included, stays unambiguous.
        names = sorted(hexlify(rm.display_name.encode("utf-8")).decode("ascii") for rm in _rooms)
        return str(uuid5(_SEGMENT_ID_NAMESPACE, str(":".join([self.IGH.component_solve_key()] + names))))

    def run(self):
        # type: () -> Tuple[List[room.Room], BldgSegment]

        rooms = [rm for rm in self.hb_rooms if rm]
        self._check_each_room_given_once(rooms)
        self._check_each_dwelling_has_its_appliances(rooms)

        # -------------------------------------------------------------------------------------
        # -- Create the Building Segment once, read-only, so every output HB Room shares it and
        # -- no later edit on any branch can change it. Its identifier is stable across solves of
        # -- this component for the same HB Rooms, so a held, stale copy meets its recompute as a
        # -- conflict, not as a second Building Segment. The HB Room names are part of it, so a
        # -- reordered tree cannot give two differently named groups one identifier.
        new_segment = self._create_bldg_segment()
        new_segment.identifier = self._segment_identifier(rooms)
        hbph_segment = new_segment.as_read_only()

        # -------------------------------------------------------------------------------------
        # -- Every HB Room in the segment gets every Thermal Bridge on any of the input HB Rooms,
        # -- as one shared collection. Raises if two different runs share an identifier.
        segment_thermal_bridges = ThermalBridgeCollection.for_rooms(rooms)

        # -------------------------------------------------------------------------------------
        # -- Set the new HBPH Building Segment on the HB rooms
        hb_rooms_ = []
        for hb_room in rooms:
            new_room = hb_room.duplicate()
            new_room_prop_ph = getattr(new_room.properties, "ph")  # type: RoomPhProperties
            new_room_prop_ph.ph_bldg_segment = hbph_segment
            new_room_prop_ph.thermal_bridges = segment_thermal_bridges
            hb_rooms_.append(new_room)

        return hb_rooms_, hbph_segment

    def __str__(self):
        return "{}()".format(self.__class__.__name__)

    def __repr__(self):
        return str(self)

    def ToString(self):
        return str(self)
