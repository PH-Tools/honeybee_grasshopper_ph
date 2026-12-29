# -*- coding: utf-8 -*-
"""Create PV gives a stable identifier; Add Renewable shares one read-only array per input.

https://github.com/PH-Tools/honeybee_ph/issues/215
"""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.hvac.add_renewable_system import GHCompo_AddRenewableEnergyDevices
from honeybee_ph_rhino.gh_compo_io.hvac.create_pv_system import GHCompo_CreatePVDevice


def _rooms(count: int) -> list[Room]:
    return [Room.from_box(f"R{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(count)]


def _pv(igh, kwh=1000.0, name=None, size=6.5):
    return GHCompo_CreatePVDevice(igh, name, kwh, size, 0.9).run()


def _add(igh, devices, rooms):
    return GHCompo_AddRenewableEnergyDevices(igh, devices, rooms).run()


def _arrays(room):
    return sorted(room.properties.ph_hvac.renewable_devices)


def test_an_unchanged_recompute_gives_the_same_array(fake_igh):
    first, second = _pv(fake_igh), _pv(fake_igh)

    assert first.identifier == second.identifier and first.has_same_configuration(second)
    assert first.display_name == "__unnamed_pv_system__"


def test_an_edited_recompute_conflicts_with_a_held_copy(fake_igh):
    held = _add(fake_igh, [_pv(fake_igh, 1000)], _rooms(1))
    edited = _add(fake_igh, [_pv(fake_igh, 3000)], _rooms(1))
    for i, room in enumerate(edited):
        room.identifier = f"edited_{i}"

    with pytest.raises(Exception, match="photovoltaic_renewable_energy"):
        Model("m", held + edited).to_dict()


def test_two_components_or_iterations_make_two_arrays(fake_igh):
    first = _pv(fake_igh)
    fake_igh.solve_key = "document:component:2"  # -- The next iteration
    second = _pv(fake_igh)
    fake_igh.solve_key = "document:other-component:1"

    assert len({first.identifier, second.identifier, _pv(fake_igh).identifier}) == 3


def test_add_renewable_shares_one_read_only_array_hosted_by_the_returned_hb_rooms(fake_igh):
    array = _pv(fake_igh)
    inputs = _rooms(3)
    rooms = _add(fake_igh, [array, None], inputs)

    held = [_arrays(r) for r in rooms]
    assert all(len(h) == 1 and h[0] is held[0][0] for h in held)
    assert held[0][0].is_read_only and not array.is_read_only
    assert all(r.properties.ph_hvac.host is r for r in rooms)
    assert all(_arrays(r) == [] for r in inputs)  # -- The input HB Rooms are not changed

    data = json.loads(json.dumps(Model("m", rooms).to_dict()))
    assert [d["identifier"] for d in data["properties"]["ph_hvac"]["renewable_devices"]] == [array.identifier]


def test_add_renewable_keeps_existing_arrays_and_hot_water(fake_igh):
    system = PhHotWaterSystem()
    system.number_tap_points = 4
    roof = _pv(fake_igh, 1000, "Roof")
    fake_igh.solve_key = "document:garage:1"
    garage = _pv(fake_igh, 600, "Garage")
    rooms = _rooms(2)
    for room in rooms:
        room.properties.ph_hvac.set_hot_water_system(system)
    rooms = _add(fake_igh, [roof], rooms)
    rooms = [rooms[0]] + _add(fake_igh, [garage], rooms[1:])

    model = Model("m", rooms)
    assert sorted(d.display_name for d in model.properties.ph_hvac.renewable_devices) == ["Garage", "Roof"]
    assert [s.number_tap_points for s in model.properties.ph_hvac.hot_water_systems] == [4]
    assert [[d.display_name for d in _arrays(r)] for r in rooms] == [["Roof"], sorted(["Garage", "Roof"])]


@pytest.mark.parametrize("pv_first", [True, False], ids=["PV then segment", "segment then PV"])
def test_sparse_arrays_stay_on_their_own_hb_rooms_before_or_after_bldg_segment(fake_igh, pv_first):
    from honeybee_ph.bldg_segment import BldgSegment

    roof = _pv(fake_igh, 1000, "Roof")
    fake_igh.solve_key = "document:garage:1"
    garage = _pv(fake_igh, 600, "Garage")
    segment = BldgSegment()

    def assign(rooms):
        a, b, c = rooms
        return _add(fake_igh, [roof], [a]) + _add(fake_igh, [roof, garage], [b]) + [c]

    def segmented(rooms):
        for room in rooms:
            room.properties.ph.ph_bldg_segment = segment
        return rooms

    rooms = segmented(assign(_rooms(3))) if pv_first else assign(segmented(_rooms(3)))
    expected = [["Roof"], ["Garage", "Roof"], []]
    for model in (Model("m", rooms), Model.from_dict(json.loads(json.dumps(Model("m", rooms).to_dict())))):
        assert [sorted(d.display_name for d in _arrays(r)) for r in model.rooms] == expected


def test_adding_the_same_array_again_changes_nothing(fake_igh):
    array = _pv(fake_igh)
    rooms = _add(fake_igh, [array], _add(fake_igh, [array], _rooms(1)))

    assert len(_arrays(rooms[0])) == 1


def test_a_bare_array_size_is_kept_and_an_area_is_flagged(fake_igh):
    assert _pv(fake_igh, size=6.5).array_size == 6.5
    assert fake_igh.warnings == [] and "capacity (kW), not its area" in fake_igh.remarks[0]

    assert _pv(fake_igh, size="50 ft2").array_size == pytest.approx(4.645, abs=0.001)  # -- m2
    assert len(fake_igh.warnings) == 1 and "capacity (kW), not its area" in fake_igh.warnings[0]


@pytest.mark.parametrize("size, kw", [("10 kW", 10.0), ("6500 W", 6.5)])
def test_an_array_size_in_a_unit_of_power_is_stored_in_kw(fake_igh, size, kw):
    assert _pv(fake_igh, size=size).array_size == pytest.approx(kw)
    assert fake_igh.warnings == []


def test_an_array_size_in_an_unknown_unit_is_refused(fake_igh):
    with pytest.raises(Exception, match="I do not understand the unit: 'KWP'"):
        _pv(fake_igh, size="10 kWp")


def test_a_saved_positional_call_still_runs(fake_igh):
    # -- The saved component passes IGH, name, kWh, size and utilization in this order.
    array = GHCompo_CreatePVDevice(fake_igh, "PV", 1200, 4.0, 0.75).run()

    assert (array.photovoltaic_renewable_energy, array.array_size, array.utilization_factor) == (1200, 4.0, 0.75)
