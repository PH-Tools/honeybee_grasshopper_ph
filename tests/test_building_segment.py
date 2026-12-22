# -*- coding: utf-8 -*-
"""Contract and regression tests for ``GHCompo_BuildingSegment`` (#109, #111)."""

from __future__ import annotations

import pytest
from honeybee.room import Room
from honeybee_energy_ph.construction.thermal_bridge import PhThermalBridge
from honeybee_ph import phi, phius
from honeybee_ph.bldg_segment import BldgSegment, PhVentilationSummerBypassMode, SummerVentilation
from honeybee_ph.properties.room import RoomPhProperties
from honeybee_ph.site import Site
from honeybee_ph.thermal_bridge_collection import ThermalBridgeCollection
from honeybee_ph_standards.sourcefactors.factors import Factor
from honeybee_ph_utils.read_only import is_read_only
from ladybug_geometry.geometry3d.line import LineSegment3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.building_segment import GHCompo_BuildingSegment


def _factor_value(collection, fuel_name: str) -> float:
    return next(f.value for f in collection.factors if f.fuel_name == fuel_name)


def test_building_segment_run_populates_all_fields_and_round_trips(fake_igh) -> None:
    """All 14 component-owned fields copy cleanly onto BldgSegment and round-trip via HBJSON."""
    hb_room = Room.from_box("Zone_1", 5.0, 4.0, 3.0)
    tb = PhThermalBridge("tb_balcony_1", LineSegment3D.from_end_points(Point3D(0, 0, 0), Point3D(5, 0, 0)))
    tb.display_name = "Balcony_TB"
    hb_room.properties.ph.thermal_bridges = ThermalBridgeCollection([tb])

    site = Site()
    site.display_name = "Custom_Site"
    src_factor = Factor(fuel_name="ELECTRICITY_MIX", value=2.55, unit="kWh/kWh")
    co2_factor = Factor(fuel_name="ELECTRICITY_MIX", value=312.5, unit="g/kWh")

    phius_cert = phius.PhiusCertification()
    phius_cert.PHIUS2021_heating_demand = 12.3

    phi_cert = phi.PhiCertification(10)
    phi_cert.attributes.tfa_override = 185.5

    summer_vent = SummerVentilation()
    summer_vent.summer_bypass_mode = PhVentilationSummerBypassMode("2-Temperature Controlled")

    compo = GHCompo_BuildingSegment(
        fake_igh,
        "Tower_A",
        4,
        24,
        site,
        [src_factor],
        [co2_factor],
        phius_cert,
        phi_cert,
        "20C",
        "25C",
        "18C",
        [hb_room],
        True,
        summer_vent,
        "2",
        True,
    )
    rooms_out, seg_out = compo.run()

    assert len(rooms_out) == 1
    assert rooms_out[0] is not hb_room
    room_ph: RoomPhProperties = rooms_out[0].properties.ph
    assert room_ph.ph_bldg_segment is seg_out
    assert seg_out.is_read_only and not is_read_only(site)

    assert seg_out.display_name == "Tower_A"
    assert seg_out.num_floor_levels == 4
    assert seg_out.num_dwelling_units == 24
    # -- A read-only copy: the upstream input stays editable and unshared
    assert seg_out.site is not site and seg_out.site.to_dict() == site.to_dict()
    assert _factor_value(seg_out.source_energy_factors, "ELECTRICITY_MIX") == 2.55
    assert _factor_value(seg_out.co2e_factors, "ELECTRICITY_MIX") == 312.5
    # -- A read-only copy: the upstream input stays editable and unshared
    assert (
        seg_out.phius_certification is not phius_cert and seg_out.phius_certification.to_dict() == phius_cert.to_dict()
    )
    # -- A read-only copy: the upstream input stays editable and unshared
    assert seg_out.phi_certification is not phi_cert and seg_out.phi_certification.to_dict() == phi_cert.to_dict()
    assert seg_out.mech_room_temp == 18.0
    assert seg_out.non_combustible_materials is True
    assert seg_out.set_points.winter == 20.0
    assert seg_out.set_points.summer == 25.0
    assert seg_out.set_points.mechanical_cooling is True
    assert seg_out.wind_exposure_type.number == 2
    # -- A read-only copy: the upstream input stays editable and unshared
    assert (
        seg_out.summer_ventilation is not summer_vent and seg_out.summer_ventilation.to_dict() == summer_vent.to_dict()
    )
    assert tb.identifier in room_ph.thermal_bridges

    restored = BldgSegment.from_dict(seg_out.to_dict())
    assert restored.display_name == "Tower_A"
    assert restored.num_floor_levels == 4
    assert restored.num_dwelling_units == 24
    assert restored.site.display_name == "Custom_Site"
    assert _factor_value(restored.source_energy_factors, "ELECTRICITY_MIX") == 2.55
    assert _factor_value(restored.co2e_factors, "ELECTRICITY_MIX") == 312.5
    assert restored.phius_certification.PHIUS2021_heating_demand == 12.3
    assert restored.phi_certification.attributes.tfa_override == 185.5
    assert restored.mech_room_temp == 18.0
    assert restored.set_points.mechanical_cooling is True
    assert restored.non_combustible_materials is True
    assert restored.wind_exposure_type.number == 2
    assert restored.summer_ventilation.summer_bypass_mode.number == 2


def test_building_segment_legacy_16_arg_positional_call(fake_igh) -> None:
    """Saved .gh components calling GHCompo_BuildingSegment with 16 positional args keep working."""
    hb_room = Room.from_box("Legacy_Room", 4.0, 4.0, 3.0)
    compo = GHCompo_BuildingSegment(
        fake_igh,
        "Legacy_Seg",
        2,
        6,
        None,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "20C",
        [hb_room],
        False,
        None,
        "1",
    )
    rooms_out, seg_out = compo.run()

    assert len(rooms_out) == 1
    assert seg_out.display_name == "Legacy_Seg"
    assert seg_out.set_points.mechanical_cooling is False


def test_building_segment_tolerates_new_upstream_attributes(fake_igh, monkeypatch) -> None:
    """Adding a new field to ``honeybee_ph.bldg_segment.BldgSegment`` must never crash the worker (#109)."""
    orig_init = BldgSegment.__init__

    def _patched_init(self) -> None:
        orig_init(self)
        self.future_upstream_attr = "upstream-default"

    monkeypatch.setattr(BldgSegment, "__init__", _patched_init)

    compo = GHCompo_BuildingSegment(
        fake_igh,
        "Future_Proof",
        1,
        1,
        None,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "20C",
        [],
    )
    _, seg_out = compo.run()

    assert seg_out.display_name == "Future_Proof"
    assert seg_out.future_upstream_attr == "upstream-default"


def test_building_segment_legacy_16_and_17_arg_calls_default_is_certified_true(fake_igh) -> None:
    """Saved .gh calls omitting _is_certified (16 or 17 positional args) default is_certified to True (#111)."""
    hb_room = Room.from_box("Legacy_Cert_Room", 4.0, 4.0, 3.0)

    compo_16 = GHCompo_BuildingSegment(
        fake_igh,
        "Legacy_16",
        1,
        1,
        None,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "20C",
        [hb_room],
        False,
        None,
        "1",
    )
    _, seg_16 = compo_16.run()
    assert seg_16.is_certified is True
    assert seg_16.set_points.mechanical_cooling is False

    compo_17 = GHCompo_BuildingSegment(
        fake_igh,
        "Legacy_17",
        1,
        1,
        None,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "20C",
        [hb_room],
        False,
        None,
        "1",
        True,
    )
    _, seg_17 = compo_17.run()
    assert seg_17.is_certified is True
    assert seg_17.set_points.mechanical_cooling is True


def test_building_segment_is_certified_none_resolves_to_true(fake_igh) -> None:
    """Explicit None (blank Grasshopper input) resolves is_certified to True and round-trips (#111)."""
    hb_room = Room.from_box("Blank_Cert_Room", 4.0, 4.0, 3.0)
    compo = GHCompo_BuildingSegment(
        fake_igh,
        "Blank_Cert_Seg",
        1,
        1,
        None,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "20C",
        [hb_room],
        False,
        None,
        "1",
        False,
        None,
    )
    rooms_out, seg_out = compo.run()

    assert seg_out.is_certified is True
    assert rooms_out[0].properties.ph.ph_bldg_segment.is_certified is True
    assert seg_out.to_dict()["is_certified"] is True
    assert BldgSegment.from_dict(seg_out.to_dict()).is_certified is True


def test_building_segment_is_certified_false_and_hbjson_round_trip(fake_igh) -> None:
    """Explicit False marks a non-certified neighboring Segment and survives HBJSON round-trip (#111)."""
    hb_room = Room.from_box("Neighbor_Podium", 6.0, 5.0, 3.0)
    compo = GHCompo_BuildingSegment(
        fake_igh,
        "Adjacent_Podium",
        2,
        1,
        None,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "20C",
        [hb_room],
        False,
        None,
        "1",
        False,
        False,
    )
    rooms_out, seg_out = compo.run()

    assert len(rooms_out) == 1
    assert seg_out.is_certified is False
    assert rooms_out[0].properties.ph.ph_bldg_segment.is_certified is False
    d = seg_out.to_dict()
    assert d["is_certified"] is False
    assert BldgSegment.from_dict(d).is_certified is False


@pytest.mark.parametrize(
    ("raw_input", "expected"),
    [
        ("false", False),
        ("no", False),
        ("0", False),
        (0, False),
        ("true", True),
        ("yes", True),
        ("1", True),
        (1, True),
    ],
)
def test_building_segment_is_certified_coerces_bool_inputs(fake_igh, raw_input, expected: bool) -> None:
    """Boolean descriptor normalizes string and numeric inputs consistently with mechanical_cooling (#111)."""
    compo = GHCompo_BuildingSegment(
        fake_igh,
        "Coerced_Seg",
        1,
        1,
        None,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "20C",
        [],
        False,
        None,
        "1",
        False,
        raw_input,
    )
    _, seg_out = compo.run()
    assert seg_out.is_certified is expected


def test_building_segment_is_certified_rejects_invalid_value(fake_igh) -> None:
    """Non-boolean strings raise ValueError via ghio_validators.Boolean (#111)."""
    with pytest.raises(ValueError, match="is_certified"):
        GHCompo_BuildingSegment(
            fake_igh,
            "Invalid_Cert_Seg",
            1,
            1,
            None,
            [],
            [],
            None,
            None,
            "20C",
            "25C",
            "20C",
            [],
            False,
            None,
            "1",
            False,
            "maybe",
        )
