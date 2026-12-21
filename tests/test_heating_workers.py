# -*- coding: utf-8 -*-
"""Create Space Conditioning System gives a stable identifier; Add Mech Systems shares one read-only heater per input.

https://github.com/PH-Tools/honeybee_ph/issues/221
"""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_phhvac import heating
from honeybee_phhvac.heat_pumps import PhHeatPumpAnnual
from honeybee_phhvac.supportive_device import PhSupportiveDevice
from honeybee_phhvac.ventilation import PhVentilationSystem, Ventilator
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.hvac.add_systems import GHCompo_AddMechSystems
from honeybee_ph_rhino.gh_compo_io.hvac.create_space_conditioning_sys import GHCompo_CreateSpaceConditioningSystem


def _rooms(count: int) -> list[Room]:
    return [Room.from_box(f"R{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(count)]


def _create(igh, system_type="1", key=None, **inputs):
    if key is not None:
        igh.solve_key = f"document:{key}:1"
    # -- An unconnected input is in the dict too, as None
    values = {"_display_name": None, "_percent_bldg_heating_covered": None, "fuel": None, **inputs}
    return GHCompo_CreateSpaceConditioningSystem(igh, system_type, values).run()


def _held(room):
    return sorted(room.properties.ph_hvac.heating_systems)


@pytest.mark.parametrize(
    "system_type, class_name",
    [
        ("1-direct_electric", "PhHeatingDirectElectric"),
        ("2", "PhHeatingFossilBoiler"),
        (3, "PhHeatingWoodBoiler"),
        ("4-district_heat", "PhHeatingDistrict"),
    ],
)
def test_an_unchanged_recompute_gives_the_same_system_of_the_chosen_type(fake_igh, system_type, class_name):
    first, second = [_create(fake_igh, system_type) for _ in range(2)]

    assert first.identifier == second.identifier and first.has_same_configuration(second)
    assert (type(first).__name__, first.display_name) == (class_name, "__unnamed_system__")
    assert first.percent_coverage == 1.0


def test_two_components_or_iterations_make_two_systems_heat_pumps_included(fake_igh):
    systems = [_create(fake_igh, "1", key="a"), _create(fake_igh, "1", key="b"), _create(fake_igh, "5", key="c")]
    fake_igh.solve_key = "document:a:2"  # -- The next iteration
    systems.append(_create(fake_igh, "1"))

    assert len({s.identifier for s in systems}) == 4
    assert _create(fake_igh, "5", key="c").identifier == systems[2].identifier


@pytest.mark.parametrize(
    "typed, stored",
    [(0, 0.0), (0.0, 0.0), ("0", 0.0), (0.6, 0.6), (60, 0.6), (sum([0.05] * 20), 1.0), (None, 1.0), ("", 1.0)],
)
def test_coverage_keeps_a_typed_zero_and_a_blank_input_takes_the_default(fake_igh, typed, stored):
    assert _create(fake_igh, _percent_bldg_heating_covered=typed).percent_coverage == stored


def test_a_coverage_that_is_not_a_fraction_is_refused(fake_igh):
    with pytest.raises(ValueError, match="between 0.0 and 1.0"):
        _create(fake_igh, _percent_bldg_heating_covered=-0.5)


def test_a_typed_false_or_zero_replaces_the_types_default(fake_igh):
    boiler = _create(fake_igh, "3", in_conditioned_space=False, power_stationary_run=0, area_mech_room="")

    assert (boiler.in_conditioned_space, boiler.power_stationary_run, boiler.area_mech_room) == (False, 0, None)


@pytest.mark.parametrize(
    "system_type, typed, stored",
    [
        ("2", None, "NATURAL_GAS"),
        ("2", "1-Natural-Gas", "NATURAL_GAS"),
        ("2", "2-Oil", "OIL"),
        ("2", 2, "OIL"),
        ("2", "OIL", "OIL"),
        ("2", "1-Natural Gas", "NATURAL_GAS"),
        ("2", "natural gas", "NATURAL_GAS"),
        ("3", None, "WOOD_LOG"),
        ("3", "3-Logs", "WOOD_LOG"),
        ("3", "4-Pellets", "WOOD_PELLET"),
    ],
)
def test_the_listed_fuel_options_store_the_fuel_names_phx_reads(fake_igh, system_type, typed, stored):
    assert _create(fake_igh, system_type, fuel=typed).fuel == stored


@pytest.mark.parametrize("system_type, typed", [("2", "3-Logs"), ("3", "1"), ("2", "Coal"), ("2", 0)])
def test_a_fuel_the_boiler_does_not_burn_is_refused_naming_the_options(fake_igh, system_type, typed):
    with pytest.raises(ValueError, match="is not an option for this boiler.*[13]-"):
        _create(fake_igh, system_type, fuel=typed)


def test_one_read_only_heater_is_shared_and_the_whole_conditioning_list_is_applied_without_ventilation(fake_igh):
    main = _create(fake_igh, "1", key="a", _percent_bldg_heating_covered=0.6)
    backup = _create(fake_igh, "2", key="b", _percent_bldg_heating_covered=0.3)
    heat_pump = _create(fake_igh, "5", key="c", _percent_bldg_heating_covered=0.1)
    pump, inputs = PhSupportiveDevice(), _rooms(3)

    rooms = GHCompo_AddMechSystems(None, [main, heat_pump, None, backup], [pump], inputs).run()

    held = [_held(r) for r in rooms]
    assert all(len(h) == 2 and h[0] is held[0][0] and h[1] is held[0][1] for h in held)
    assert held[0][0].is_read_only and not main.is_read_only
    for room in rooms:
        hvac = room.properties.ph_hvac
        assert hvac.host is room
        assert [type(p) for p in hvac.heat_pump_systems] == [PhHeatPumpAnnual] and len(hvac.supportive_devices) == 1
    assert all(_held(r) == [] for r in inputs)  # -- The input HB Rooms are not changed

    data = json.loads(json.dumps(Model("m", rooms).to_dict()))
    written = data["properties"]["ph_hvac"]["heating_systems"]
    assert {d["identifier"]: d["percent_coverage"] for d in written} == {main.identifier: 0.6, backup.identifier: 0.3}


def test_a_second_component_adds_to_the_heaters_and_an_equal_one_changes_nothing(fake_igh):
    main, backup = _create(fake_igh, "1", key="a"), _create(fake_igh, "4", key="b")
    ventilation = PhVentilationSystem()
    ventilation.ventilation_unit = Ventilator()
    a, b, bypassed = _rooms(3)
    a, b = GHCompo_AddMechSystems(ventilation, [main], [], [a, b]).run()
    (b,) = GHCompo_AddMechSystems(None, [backup, main], [], [b]).run()

    reloaded = Model.from_dict(json.loads(json.dumps(Model("m", [a, b, bypassed]).to_dict())))
    for rooms in ([a, b, bypassed], reloaded.rooms):
        assert [{s.heating_type for s in _held(r)} for r in rooms] == [
            {"PhHeatingDirectElectric"},
            {"PhHeatingDirectElectric", "PhHeatingDistrict"},
            set(),
        ]
        assert rooms[1].properties.ph_hvac.ventilation_system.identifier == ventilation.identifier
    assert GHCompo_AddMechSystems(None, [main], [], []).run() == []


def test_an_edited_recompute_conflicts_with_a_held_copy(fake_igh):
    held = GHCompo_AddMechSystems(None, [_create(fake_igh)], [], _rooms(1)).run()
    edited_heater = _create(fake_igh, _percent_bldg_heating_covered=0.5)
    edited = GHCompo_AddMechSystems(None, [edited_heater], [], _rooms(1)).run()
    edited[0].identifier = "edited"

    with pytest.raises(Exception, match="percent_coverage"):
        Model("m", held + edited).to_dict()
    with pytest.raises(ValueError, match="percent_coverage"):
        GHCompo_AddMechSystems(None, [edited_heater], [], held).run()


def test_a_saved_component_passes_its_inputs_positionally(fake_igh):
    """The saved script calls (IGH, _system_type, input_values_dict), with every input node in the dict."""
    values = {"_system_type": "2", "_display_name": "Boiler", "_percent_bldg_heating_covered": 1.0, "fuel": "2-Oil"}
    values["----------------------------"] = None
    boiler = GHCompo_CreateSpaceConditioningSystem(fake_igh, "2", values).run()

    assert isinstance(boiler, heating.PhHeatingFossilBoiler)
    assert (boiler.display_name, boiler.fuel) == ("Boiler", "OIL")
