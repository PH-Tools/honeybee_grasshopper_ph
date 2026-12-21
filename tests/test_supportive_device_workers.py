# -*- coding: utf-8 -*-
"""Create Supportive Device gives a stable identifier; both 'Add' components share one read-only device per input.

https://github.com/PH-Tools/honeybee_ph/issues/217
"""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.hvac.add_supportive_devices import GHCompo_AddMechSupportiveDevices
from honeybee_ph_rhino.gh_compo_io.hvac.add_systems import GHCompo_AddMechSystems
from honeybee_ph_rhino.gh_compo_io.hvac.create_supportive_device import GHCompo_CreateSupportiveDevice


def _rooms(count: int) -> list[Room]:
    return [Room.from_box(f"R{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(count)]


def _pump(igh, watts=10.0, name="Pump", device_type="4", quantity=2, inside=True, khrs=1.0, ihg=None, profile=None):
    # -- The saved component passes its inputs in this order.
    return GHCompo_CreateSupportiveDevice(igh, name, device_type, quantity, inside, watts, khrs, ihg, profile).run()


def _add(devices, rooms):
    return GHCompo_AddMechSupportiveDevices(devices, rooms).run()


def _add_with_mech_systems(devices, rooms):
    return GHCompo_AddMechSystems(None, [], devices, rooms).run()


both_add_paths = pytest.mark.parametrize("add", [_add, _add_with_mech_systems], ids=["Add Supportive", "Add Mech"])


def _held(room):
    return sorted(room.properties.ph_hvac.supportive_devices)


def _names(rooms):
    return [sorted(d.display_name for d in _held(r)) for r in rooms]


def test_an_unchanged_recompute_gives_the_same_device(fake_igh):
    first, second = _pump(fake_igh, name=None), _pump(fake_igh, name=None)

    assert first.identifier == second.identifier and first.has_same_configuration(second)
    assert first.display_name == "__unnamed_device__"


def test_two_components_or_iterations_make_two_devices(fake_igh):
    first = _pump(fake_igh)
    fake_igh.solve_key = "document:component:2"  # -- The next iteration
    second = _pump(fake_igh)
    fake_igh.solve_key = "document:other-component:1"

    assert len({first.identifier, second.identifier, _pump(fake_igh).identifier}) == 3


def test_explicit_zeros_and_false_are_kept_and_blank_inputs_take_the_defaults(fake_igh):
    off = _pump(fake_igh, watts=0, quantity=0, inside=False, khrs=0, ihg=0)
    assert (off.quantity, off.in_conditioned_space) == (0, False)
    assert (off.norm_energy_demand_W, off.annual_period_operation_khrs, off.ihg_utilization_factor) == (0, 0, 0)

    blank = _pump(fake_igh, watts=None, quantity=None, inside=None, khrs=None)
    assert (blank.quantity, blank.in_conditioned_space) == (1, True)
    assert (blank.norm_energy_demand_W, blank.annual_period_operation_khrs, blank.ihg_utilization_factor) == (
        0.0,
        8.760,
        1.0,
    )


@pytest.mark.parametrize("device_type, profile, expected", [("6", None, 4), ("4", None, 2), ("6", "1", 1)])
def test_the_heat_gain_profile_follows_the_type_unless_given(fake_igh, device_type, profile, expected):
    assert _pump(fake_igh, device_type=device_type, profile=profile).ihg_usage_profile == expected


@both_add_paths
def test_one_read_only_device_is_shared_and_hosted_by_the_returned_hb_rooms(fake_igh, add):
    pump, inputs = _pump(fake_igh), _rooms(3)
    rooms = add([pump, None], inputs)

    held = [_held(r) for r in rooms]
    assert all(len(h) == 1 and h[0] is held[0][0] for h in held)
    assert held[0][0].is_read_only and not pump.is_read_only
    assert all(r.properties.ph_hvac.host is r for r in rooms)
    assert all(_held(r) == [] for r in inputs)  # -- The input HB Rooms are not changed

    data = json.loads(json.dumps(Model("m", rooms).to_dict()))
    assert [d["identifier"] for d in data["properties"]["ph_hvac"]["supportive_devices"]] == [pump.identifier]


@both_add_paths
def test_a_subset_an_empty_branch_and_a_bypassed_hb_room_keep_their_own_devices(fake_igh, add):
    pump = _pump(fake_igh)
    fake_igh.solve_key = "document:fan:1"
    fan = _pump(fake_igh, 5, "Fan", "10")
    a, b, bypassed = _rooms(3)
    a, b = add([pump], [a, b])
    (b,) = add([fan, pump], [b])  # -- The pump again changes nothing
    (a,) = add([], [a])

    assert add([pump], []) == []
    assert _names([a, b, bypassed]) == [["Pump"], ["Fan", "Pump"], []]
    reloaded = Model.from_dict(json.loads(json.dumps(Model("m", [a, b, bypassed]).to_dict())))
    assert _names(reloaded.rooms) == [["Pump"], ["Fan", "Pump"], []]


def test_both_add_paths_give_the_same_hb_rooms(fake_igh):
    pump = _pump(fake_igh)
    a, b = [add([pump], _rooms(2)) for add in (_add, _add_with_mech_systems)]

    assert [r.properties.ph_hvac.to_dict() for r in a] == [r.properties.ph_hvac.to_dict() for r in b]


@both_add_paths
def test_an_edited_recompute_conflicts_with_a_held_copy(fake_igh, add):
    held = add([_pump(fake_igh, 10)], _rooms(1))
    edited = add([_pump(fake_igh, 50)], _rooms(1))
    edited[0].identifier = "edited"

    with pytest.raises(Exception, match="norm_energy_demand_W"):
        Model("m", held + edited).to_dict()
    with pytest.raises(ValueError, match="norm_energy_demand_W"):
        add([_pump(fake_igh, 50)], held)
