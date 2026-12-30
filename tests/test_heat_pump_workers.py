# -*- coding: utf-8 -*-
"""Create Cooling Params and Create Space Conditioning System build one stable heat pump; Add Mech Systems shares it.

https://github.com/PH-Tools/honeybee_ph/issues/223
"""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_phhvac.heat_pumps import PhHeatPumpAnnual, PhHeatPumpRatedMonthly
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.hvac import create_cooling_params as cooling_worker
from honeybee_ph_rhino.gh_compo_io.hvac import create_space_conditioning_sys as system_worker
from honeybee_ph_rhino.gh_compo_io.hvac.add_systems import GHCompo_AddMechSystems

COOLING_TYPES = {"ventilation": 1, "recirculation": 2, "dehumidification": 3, "panel": 4}
COOLING_INPUTS = dict(system_worker._COOLING_INPUTS)


def _rooms(count: int) -> list[Room]:
    return [Room.from_box(f"R{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(count)]


def _run(worker, component, igh, type_id, **inputs):
    """Run a dynamic component: every input node is in the dict, None when it is not connected."""
    nodes = worker.get_component_inputs(str(type_id)).values()
    values = {node.name: None for node in nodes}
    assert set(inputs) <= set(values), set(inputs) - set(values)
    return component(igh, type_id, dict(values, **inputs)).run()


def _cooling(igh, mode, **inputs):
    return _run(cooling_worker, cooling_worker.GHCompo_CreateCoolingSystem, igh, COOLING_TYPES[mode], **inputs)


def _heat_pump(igh, type_id=5, key="hp", cooling=None, **inputs):
    igh.solve_key = f"document:{key}:1"
    inputs.update({COOLING_INPUTS[mode]: params for mode, params in (cooling or {}).items()})
    return _run(system_worker, system_worker.GHCompo_CreateSpaceConditioningSystem, igh, type_id, **inputs)


def _held(room):
    return sorted(room.properties.ph_hvac.heat_pump_systems)


@pytest.mark.parametrize("mode", list(COOLING_TYPES))
@pytest.mark.parametrize("type_id", [5, 6])
def test_an_unchanged_recompute_gives_the_same_heat_pump_cooling_included(fake_igh, type_id, mode):
    first, second = [_heat_pump(fake_igh, type_id, cooling={mode: _cooling(fake_igh, mode)}) for _ in range(2)]

    assert first.identifier == second.identifier and first.has_same_configuration(second)
    used = [m for m in COOLING_TYPES if getattr(first.cooling_params, m).used]
    assert used == [mode]
    rooms = GHCompo_AddMechSystems(None, [first], [], _rooms(2)).run()
    (room,) = GHCompo_AddMechSystems(None, [second], [], rooms[:1]).run()
    assert len(Model("m", [room, rooms[1]]).properties.ph_hvac.heat_pump_systems) == 1


def test_a_changed_cooling_input_conflicts_with_a_held_copy(fake_igh):
    (held,) = GHCompo_AddMechSystems(
        None, [_heat_pump(fake_igh, cooling={"panel": _cooling(fake_igh, "panel")})], [], _rooms(1)
    ).run()
    edited = _heat_pump(fake_igh, cooling={"panel": _cooling(fake_igh, "panel", annual_COP=5.0)})

    with pytest.raises(ValueError, match="Two different Heat Pump Systems.*cooling_params"):
        GHCompo_AddMechSystems(None, [edited], [], [held]).run()


def test_two_heat_pumps_fed_by_one_cooling_params_component_share_nothing(fake_igh):
    recirculation = _cooling(fake_igh, "recirculation", capacity="6 KW")
    recirculation.user_data["note"] = ["a"]
    pumps = [_heat_pump(fake_igh, i, key=str(i), cooling={"recirculation": recirculation}) for i in (5, 6)]
    first, second = [p.cooling_params.recirculation for p in pumps]

    assert first.to_dict() == second.to_dict() and first.capacity == 6.0
    first.user_data["note"].append("b")
    first.capacity = 1.0
    assert (second.user_data["note"], second.capacity) == (["a"], 6.0)
    assert (recirculation.user_data["note"], recirculation.capacity) == (["a"], 6.0)


@pytest.mark.parametrize("typed, stored", [(0.4, 0.4), (40, 0.4), (100, 1.0), (0, 0.0), ("", 1.0), (None, 1.0)])
def test_the_cooling_coverage_input_is_applied_apart_from_heating(fake_igh, typed, stored):
    """v1 showed this input and never read it: cooling coverage was always 100%."""
    cooling = {"panel": _cooling(fake_igh, "panel")}
    heat_pump = _heat_pump(
        fake_igh, cooling=cooling, _percent_bldg_heating_covered=0.7, _percent_bldg_cooling_covered=typed
    )

    assert (heat_pump.percent_coverage, heat_pump.cooling_params.percent_coverage) == (0.7, stored)


@pytest.mark.parametrize("type_id", [5, 6])
def test_the_cooling_coverage_of_a_heating_only_heat_pump_changes_nothing(fake_igh, type_id):
    first, second = [_heat_pump(fake_igh, type_id, _percent_bldg_cooling_covered=c) for c in (0.4, 0.7)]

    assert first.has_same_configuration(second)


def test_a_cooling_coverage_that_is_not_a_fraction_is_refused(fake_igh):
    with pytest.raises(ValueError, match="cooling_percent_coverage.*between 0.0 and 1.0"):
        _heat_pump(fake_igh, _percent_bldg_cooling_covered=-0.5)


def test_the_unused_coverage_input_of_create_cooling_params_says_where_to_set_it(fake_igh):
    _cooling(fake_igh, "panel")
    assert fake_igh.warnings == []

    _cooling(fake_igh, "panel", percent_coverage=0.5)
    assert "_percent_bldg_cooling_covered" in fake_igh.warnings[0]


def test_monthly_points_keep_their_order_and_a_zero_degree_rating_temperature(fake_igh):
    heat_pump = _heat_pump(fake_igh, 6, monthly_COPS=["2.1", 4.3], monthly_temps=["17 F", 0])

    assert isinstance(heat_pump, PhHeatPumpRatedMonthly)
    assert heat_pump.monthly_COPS == [2.1, 4.3]
    assert heat_pump.monthly_temps == [pytest.approx(-8.333, abs=0.001), 0]


@pytest.mark.parametrize(
    "type_id, inputs",
    [
        (5, {"annual_COP": 0}),
        (5, {"annual_COP": "0"}),
        (5, {"total_system_perf_ratio": -0.4}),
        (6, {"monthly_COPS": [2.5, 0]}),
        (5, {"annual_COP": "high"}),
    ],
)
def test_a_performance_value_that_cannot_be_is_refused(fake_igh, type_id, inputs):
    with pytest.raises(ValueError, match=f"{next(iter(inputs))}' must be (greater than 0|a number)"):
        _heat_pump(fake_igh, type_id, **inputs)


def test_a_blank_performance_input_takes_the_default_and_text_becomes_a_number(fake_igh):
    assert _heat_pump(fake_igh, annual_COP="").annual_COP == PhHeatPumpAnnual().annual_COP
    assert _heat_pump(fake_igh, annual_COP="3.2").annual_COP == 3.2


@pytest.mark.parametrize(
    "inputs, stored",
    [
        ({}, (2.5, 0.4)),
        ({"annual_COP": "4"}, (4.0, 0.25)),
        ({"total_system_perf_ratio": "0.25", "annual_COP": ""}, (4.0, 0.25)),
        # -- Both typed: kept as typed if one is the rounded inverse of the other
        ({"annual_COP": 3, "total_system_perf_ratio": 0.33}, (3.0, 0.33)),
        ({"annual_COP": 8, "total_system_perf_ratio": 0.13}, (8.0, 0.13)),
        ({"annual_COP": 1.1, "total_system_perf_ratio": 0.8889}, (1.1, 0.8889)),
    ],
)
def test_the_annual_cop_and_the_performance_ratio_are_the_inverse_of_each_other(fake_igh, inputs, stored):
    heat_pump = _heat_pump(fake_igh, 5, **inputs)

    assert (heat_pump.annual_COP, heat_pump.total_system_perf_ratio) == stored


@pytest.mark.parametrize("cop, ratio", [(4, 0.4), ("4", "0.24"), (2.5, 2.5)])
def test_a_cop_and_a_performance_ratio_that_contradict_are_refused(fake_igh, cop, ratio):
    with pytest.raises(ValueError, match="'annual_COP'.*'total_system_perf_ratio'.*do not agree"):
        _heat_pump(fake_igh, 5, annual_COP=cop, total_system_perf_ratio=ratio)


def test_one_monthly_point_is_used_for_both(fake_igh):
    heat_pump = _heat_pump(fake_igh, 6, monthly_COPS=[2.8], monthly_temps=["0 C"])

    assert (heat_pump.monthly_COPS, heat_pump.monthly_temps) == ([2.8, 2.8], [0, 0])


@pytest.mark.parametrize("value, shown", [(None, "null"), ("", "''"), ("abc", "'abc'"), ("-", "'-'")])
@pytest.mark.parametrize("name", ["monthly_COPS", "monthly_temps"])
def test_a_monthly_point_without_a_number_is_refused(fake_igh, name, value, shown):
    """It was read as 0: a rating temperature of 0 C, with no message."""
    points = dict({"monthly_COPS": [4.0, 3.0], "monthly_temps": [8.0, -8.0]}, **{name: [value, 3.0]})

    with pytest.raises(ValueError, match="'{}' has a value that is not a number: {}".format(name, shown)):
        _heat_pump(fake_igh, 6, **points)


@pytest.mark.parametrize(
    "name, values", [("monthly_COPS", [2.1, 3.2, 4.3]), ("monthly_temps", ["17 F", "35 F", "47 F"])]
)
def test_a_third_monthly_point_is_refused(fake_igh, name, values):
    with pytest.raises(ValueError, match=f"'{name}' takes one or two values. Got: 3"):
        _heat_pump(fake_igh, 6, **{name: values})


@pytest.mark.parametrize("mode", list(COOLING_TYPES))
def test_a_cooling_cop_is_a_number_above_zero_or_the_default(fake_igh, mode):
    assert _cooling(fake_igh, mode).annual_COP == _cooling(fake_igh, mode, annual_COP="").annual_COP == 2.0
    assert _cooling(fake_igh, mode, annual_COP="3.2").annual_COP == 3.2
    with pytest.raises(ValueError, match="annual_COP.*cannot be zero"):
        _cooling(fake_igh, mode, annual_COP=0)


@pytest.mark.parametrize("typed, stored", [(False, False), ("False", False), (True, True), (None, True), ("", True)])
def test_a_constant_airflow_can_be_chosen(fake_igh, typed, stored):
    """v1 read a typed False as True."""
    assert _cooling(fake_igh, "recirculation", flow_rate_variable=typed).flow_rate_variable is stored


def test_explicit_zeros_of_a_cooling_mode_are_kept(fake_igh):
    params = _cooling(fake_igh, "recirculation", capacity=0, min_coil_temp=0, flow_rate_m3_s=0)

    assert (params.capacity, params.min_coil_temp, params.flow_rate_m3_hr) == (0, 0, 0)


def test_cooling_params_of_another_mode_are_refused_naming_the_input(fake_igh):
    """v1 copied their values over: a panel in the recirculation input became 10 kW of recirculation cooling."""
    with pytest.raises(TypeError, match="_cooling_params_recirculation_air.*Recirculation.*Panel"):
        _heat_pump(fake_igh, cooling={"recirculation": _cooling(fake_igh, "panel")})


def test_one_read_only_heat_pump_is_shared_and_saved_once(fake_igh):
    cooling = {m: _cooling(fake_igh, m) for m in ("recirculation", "dehumidification")}
    main = _heat_pump(fake_igh, 5, key="a", cooling=cooling, _percent_bldg_cooling_covered=0.8)
    backup = _heat_pump(fake_igh, 6, key="b", _percent_bldg_heating_covered=0.2)
    inputs = _rooms(3)

    rooms = GHCompo_AddMechSystems(None, [main, backup], [], inputs).run()

    held = [_held(r) for r in rooms]
    assert all(len(h) == 2 and h[0] is held[0][0] and h[1] is held[0][1] for h in held)
    assert held[0][0].is_read_only and not main.is_read_only
    assert all(_held(r) == [] for r in inputs)  # -- The input HB Rooms are not changed

    data = json.loads(json.dumps(Model("m", rooms).to_dict()))
    written = {d["identifier"]: d for d in data["properties"]["ph_hvac"]["heat_pump_systems"]}
    assert written == {s.identifier: json.loads(json.dumps(s.to_dict())) for s in (main, backup)}
