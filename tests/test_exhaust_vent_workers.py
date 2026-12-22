# -*- coding: utf-8 -*-
"""Create Exhaust Ventilator gives a stable identifier; Add Exhaust Ventilator shares one read-only device per input.

https://github.com/PH-Tools/honeybee_ph/issues/219
"""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.hvac.add_exhaust_vent import GHCompo_AddExhaustVent
from honeybee_ph_rhino.gh_compo_io.hvac.create_exhaust_vent import GHCompo_CreateExhaustVent


def _rooms(count: int) -> list[Room]:
    return [Room.from_box(f"R{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(count)]


def _fan(igh, name="Fan", device_type="3-User Defined", flow="0.05", minutes=60.0, *quantity):
    # -- The saved component passes its inputs in this order. Older ones have no quantity.
    return GHCompo_CreateExhaustVent(igh, name, device_type, flow, minutes, *quantity).run()


def _add(igh, devices, rooms):
    return GHCompo_AddExhaustVent(igh, devices, rooms).run()


def _held(room):
    return sorted(room.properties.ph_hvac.exhaust_vent_devices)


def _names(rooms):
    return [sorted(d.display_name for d in _held(r)) for r in rooms]


@pytest.mark.parametrize(
    "device_type, class_name, default_name",
    [
        ("1-Dryer", "ExhaustVentDryer", "_unnamed_dryer_exh_"),
        ("2", "ExhaustVentKitchenHood", "_unnamed_kitchen_hood_exh_"),
        (3, "ExhaustVentUserDefined", "_unnamed_user_defined_exh_"),
    ],
)
def test_an_unchanged_recompute_gives_the_same_device_of_the_chosen_type(
    fake_igh, device_type, class_name, default_name
):
    first, second = [_fan(fake_igh, None, device_type) for _ in range(2)]

    assert first.identifier == second.identifier and first.has_same_configuration(second)
    assert (type(first).__name__, first.display_name) == (class_name, default_name)


def test_two_components_or_iterations_make_two_devices(fake_igh):
    first = _fan(fake_igh)
    fake_igh.solve_key = "document:component:2"  # -- The next iteration
    second = _fan(fake_igh)
    fake_igh.solve_key = "document:other-component:1"

    assert len({first.identifier, second.identifier, _fan(fake_igh).identifier}) == 3


@pytest.mark.parametrize("zero", [0, 0.0, "0"])
def test_explicit_zeros_are_kept_and_blank_inputs_take_the_defaults(fake_igh, zero):
    off = _fan(fake_igh, "Off", "3", zero, zero, zero)
    assert (off.exhaust_flow_rate_m3s, off.annual_runtime_minutes, off.quantity) == (0.0, 0.0, 0)

    for runtime in (None, ""):
        blank = _fan(fake_igh, "Blank", "3", None, runtime)
        assert (blank.exhaust_flow_rate_m3s, blank.annual_runtime_minutes, blank.quantity) == (0.0, 0.0, 1)


def test_no_type_warns_and_makes_nothing(fake_igh):
    assert _fan(fake_igh, device_type=None) is None
    assert fake_igh.warnings


def test_one_read_only_device_is_shared_and_hosted_by_the_returned_hb_rooms(fake_igh):
    fan, inputs = _fan(fake_igh, "Fan", "3", "0.05", 60.0, 3), _rooms(3)
    rooms = _add(fake_igh, [fan, None], inputs)

    held = [_held(r) for r in rooms]
    assert all(len(h) == 1 and h[0] is held[0][0] for h in held)
    assert held[0][0].is_read_only and not fan.is_read_only
    assert all(r.properties.ph_hvac.host is r for r in rooms)
    assert all(_held(r) == [] for r in inputs)  # -- The input HB Rooms are not changed

    data = json.loads(json.dumps(Model("m", rooms).to_dict()))
    (written,) = data["properties"]["ph_hvac"]["exhaust_vent_devices"]
    assert (written["identifier"], written["quantity"]) == (fan.identifier, 3)


def test_a_subset_an_empty_branch_and_a_bypassed_hb_room_keep_their_own_devices(fake_igh):
    hood = _fan(fake_igh, "Hood", "2")
    fake_igh.solve_key = "document:dryer:1"
    dryer = _fan(fake_igh, "Dryer", "1")
    a, b, bypassed = _rooms(3)
    a, b = _add(fake_igh, [hood], [a, b])
    (b,) = _add(fake_igh, [dryer, hood], [b])  # -- The hood again changes nothing
    (a,) = _add(fake_igh, [], [a])

    assert _add(fake_igh, [hood], []) == []
    reloaded = Model.from_dict(json.loads(json.dumps(Model("m", [a, b, bypassed]).to_dict())))
    assert _names([a, b, bypassed]) == _names(reloaded.rooms) == [["Hood"], ["Dryer", "Hood"], []]


def test_an_edited_recompute_conflicts_with_a_held_copy(fake_igh):
    held = _add(fake_igh, [_fan(fake_igh, flow="0.05")], _rooms(1))
    edited = _add(fake_igh, [_fan(fake_igh, flow="0.1")], _rooms(1))
    edited[0].identifier = "edited"

    with pytest.raises(Exception, match="exhaust_flow_rate_m3s"):
        Model("m", held + edited).to_dict()
    with pytest.raises(ValueError, match="exhaust_flow_rate_m3s"):
        _add(fake_igh, [_fan(fake_igh, flow="0.1")], held)
