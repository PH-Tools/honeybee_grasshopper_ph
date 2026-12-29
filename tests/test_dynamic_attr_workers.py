# -*- coding: utf-8 -*-
"""Contract and upstream-drift smoke tests for dynamic-attribute and core GHCompo workers."""

from __future__ import annotations

import pytest
from honeybee_energy_ph.boundarycondition import PhAdditionalZone
from honeybee_ph import foundations, phi, phius
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_phhvac import heating, hot_water_devices

from honeybee_ph_rhino.gh_compo_io.addnl_zone import GHCompo_AdditionalZone
from honeybee_ph_rhino.gh_compo_io.cert.Phi import GHCompo_PhiCertification
from honeybee_ph_rhino.gh_compo_io.cert.Phius import GHCompo_PhiusCertification
from honeybee_ph_rhino.gh_compo_io.foundations_create import GHCompo_CreateFoundations
from honeybee_ph_rhino.gh_compo_io.hvac.create_space_conditioning_sys import (
    GHCompo_CreateSpaceConditioningSystem,
)
from honeybee_ph_rhino.gh_compo_io.program.create_elec_equip import GHCompo_CreateElecEquip
from honeybee_ph_rhino.gh_compo_io.shw.create_heater import GHCompo_CreateSHWHeater


def test_create_foundations_tolerates_new_upstream_attr(fake_igh, monkeypatch) -> None:
    """``GHCompo_CreateFoundations`` builds a real PhFoundation and survives new upstream fields."""
    orig_init = foundations.PhSlabOnGrade.__init__

    def _patched_init(self) -> None:
        orig_init(self)
        self.future_foundation_attr = "default"

    monkeypatch.setattr(foundations.PhSlabOnGrade, "__init__", _patched_init)

    compo = GHCompo_CreateFoundations(
        fake_igh,
        "3",
        {"_display_name": "Slab_1", "floor_slab_exposed_perimeter_m": 40.0},
    )
    fnd = compo.run()

    assert isinstance(fnd, foundations.PhSlabOnGrade)
    assert fnd.display_name == "Slab_1"
    assert fnd.floor_slab_exposed_perimeter_m == 40.0
    assert fnd.future_foundation_attr == "default"
    restored = foundations.PhSlabOnGrade.from_dict(fnd.to_dict())
    assert restored.display_name == "Slab_1"
    assert restored.floor_slab_exposed_perimeter_m == 40.0


def test_create_space_conditioning_sys_tolerates_new_upstream_attr(fake_igh, monkeypatch) -> None:
    """``GHCompo_CreateSpaceConditioningSystem`` builds a real heating system and survives new upstream fields."""
    orig_init = heating.PhHeatingDirectElectric.__init__

    def _patched_init(self) -> None:
        orig_init(self)
        self.future_hvac_attr = 42

    monkeypatch.setattr(heating.PhHeatingDirectElectric, "__init__", _patched_init)

    compo = GHCompo_CreateSpaceConditioningSystem(
        fake_igh,
        "1",
        {"_display_name": "Baseboard_1", "_percent_bldg_heating_covered": 0.65},
    )
    sys_obj = compo.run()

    assert isinstance(sys_obj, heating.PhHeatingDirectElectric)
    assert sys_obj.display_name == "Baseboard_1"
    assert sys_obj.percent_coverage == 0.65
    assert sys_obj.future_hvac_attr == 42


def test_create_elec_equip_builds_real_equipment(fake_igh) -> None:
    """``GHCompo_CreateElecEquip`` constructs real PH equipment with dynamic attribute lookup."""
    compo = GHCompo_CreateElecEquip(
        fake_igh,
        "1",
        {"display_name": "Dishwasher_1"},
    )
    equip_list = compo.run()

    assert len(equip_list) == 1
    assert equip_list[0].display_name == "Dishwasher_1"
    assert equip_list[0].to_dict()["display_name"] == "Dishwasher_1"


@pytest.mark.parametrize(
    "type_, code, warned",
    [
        ("1", 5, False),
        ("1", 3, True),
        ("4", 5, False),
        ("4", 1, True),
        ("13", 1, True),
        ("16", 8, False),
        ("16", 2, True),
    ],
)
def test_a_reference_quantity_that_does_not_fit_the_type_is_used_with_a_warning(fake_igh, type_, code, warned) -> None:
    (equipment,) = GHCompo_CreateElecEquip(fake_igh, type_, {"reference_quantity": code}).run()

    assert equipment.reference_quantity == code
    assert ["'ref_quantity' {} does not fit".format(code) in text for text in fake_igh.warnings] == [True] * warned


@pytest.mark.parametrize("type_", sorted(GHCompo_CreateElecEquip.equipment_classes, key=str))
def test_the_default_reference_quantity_has_no_warning(fake_igh, type_) -> None:
    GHCompo_CreateElecEquip(fake_igh, str(type_ or ""), {}).run()

    assert not [text for text in fake_igh.warnings if "ref_quantity" in text]


def test_create_shw_heater_tolerates_new_upstream_attr(fake_igh, monkeypatch) -> None:
    """``GHCompo_CreateSHWHeater`` builds a real SHW heater and survives new upstream fields."""
    orig_init = hot_water_devices.PhHvacHotWaterHeaterElectric.__init__

    def _patched_init(self) -> None:
        orig_init(self)
        self.future_heater_attr = True

    monkeypatch.setattr(hot_water_devices.PhHvacHotWaterHeaterElectric, "__init__", _patched_init)

    compo = GHCompo_CreateSHWHeater(
        fake_igh,
        "1",
        {"display_name": "DHW_Elec_1"},
    )
    heater = compo.run()

    assert isinstance(heater, hot_water_devices.PhHvacHotWaterHeaterElectric)
    assert heater.display_name == "DHW_Elec_1"
    assert heater.future_heater_attr is True


def test_additional_zone_builds_real_bc_and_round_trips(fake_igh) -> None:
    """``GHCompo_AdditionalZone`` emits a valid ``PhAdditionalZone`` BC that round-trips."""
    monthly_temps = [0.0, 2.0, 6.0, 12.0, 17.0, 22.0, 25.0, 24.0, 20.0, 14.0, 8.0, 3.0]
    compo = GHCompo_AdditionalZone(
        fake_igh,
        "Unheated_Garage",
        "10C",
        monthly_temps,
    )
    bc = compo.run()

    assert isinstance(bc, PhAdditionalZone)
    assert bc.zone_name == "Unheated_Garage"
    restored = PhAdditionalZone.from_dict(bc.to_dict())
    assert restored.zone_name == "Unheated_Garage"


def test_phius_and_phi_certification_workers_round_trip(fake_igh) -> None:
    """Core certification workers build valid Phius/PHI objects compatible with BldgSegment."""
    phius_compo = GHCompo_PhiusCertification(
        fake_igh,
        "9",
        "1",
        "1",
        "1",
        "1",
        15.0,
        15.0,
        10.0,
        10.0,
        None,
    )
    phius_cert = phius_compo.run()
    assert isinstance(phius_cert, phius.PhiusCertification)
    assert phius.PhiusCertification.from_dict(phius_cert.to_dict()).to_dict() == phius_cert.to_dict()

    phi_compo = GHCompo_PhiCertification(
        fake_igh,
        10,
        {
            "_building_use_type": "10-RESIDENTIAL BUILDING: RESIDENTIAL (DEFAULT)",
            "_ihg_type": "2-STANDARD",
            "_certification_type": "10-PASSIVE HOUSE",
            "_certification_class": "10-CLASSIC | PER (RENEWABLE)",
            "_primary_energy_type": "1-STANDARD",
            "_retrofit": "1-NEW BUILDING",
            "_tfa_override": None,
        },
    )
    phi_cert = phi_compo.run()
    assert isinstance(phi_cert, phi.PhiCertification)
    assert phi.PhiCertification.from_dict(phi_cert.to_dict()).to_dict() == phi_cert.to_dict()

    seg = BldgSegment()
    seg.phius_certification = phius_cert
    seg.phi_certification = phi_cert
    restored_seg = BldgSegment.from_dict(seg.to_dict())
    assert restored_seg.display_name == seg.display_name
    assert restored_seg.phius_certification.to_dict() == phius_cert.to_dict()
    assert restored_seg.phi_certification.to_dict() == phi_cert.to_dict()
