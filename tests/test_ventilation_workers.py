# -*- coding: utf-8 -*-
"""Ventilation creators give stable identifiers; Add Mech Systems shares one read-only system.

https://github.com/PH-Tools/honeybee_ph/issues/211
"""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_phhvac.heating import PhHeatingDirectElectric
from honeybee_phhvac.ventilation import PhVentilationSystem, Ventilator
from ladybug_geometry.geometry3d.line import LineSegment3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.hvac.add_systems import GHCompo_AddMechSystems
from honeybee_ph_rhino.gh_compo_io.hvac.create_vent_duct import GHCompo_CreateVentDuct
from honeybee_ph_rhino.gh_compo_io.hvac.create_vent_sys import GHCompo_CreateVentSystem
from honeybee_ph_rhino.gh_compo_io.hvac.create_ventilator import GHCompo_CreatePhVentilator


def _rooms(count: int) -> list[Room]:
    return [Room.from_box(f"R{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(count)]


def _ventilator(igh, sensible=0.8):
    return GHCompo_CreatePhVentilator(igh, "ERV", sensible, None, None, None, None, None).run()


def _duct(igh, duct_type="1", length=3.0):
    worker = GHCompo_CreateVentDuct(igh, None, "Duct", duct_type, None, None, None, None, None, None)
    worker.geometry_segments = [
        LineSegment3D.from_end_points(Point3D(0, 0, 0), Point3D(length, 0, 0)),
        LineSegment3D.from_end_points(Point3D(length, 0, 0), Point3D(length, 1, 0)),
    ]
    return worker.run()


def _system(igh, unit=None, supply=(), exhaust=()):
    return GHCompo_CreateVentSystem("Sys", "1", unit, list(supply), list(exhaust), igh).run()


def _vent(room: Room):
    return room.properties.ph_hvac.ventilation_system


# ---------------------------------------------------------------------------------------------------------------------
# -- Creators


def test_an_unchanged_recompute_gives_the_same_system_ventilator_and_ducts(fake_igh):
    build = lambda: _system(fake_igh, _ventilator(fake_igh), [_duct(fake_igh)], [_duct(fake_igh, "2")])

    first, again = build(), build()

    assert first.durable_dict() == again.durable_dict()
    assert len(first.supply_ducting[0].segments) == 2


def test_another_component_or_iteration_gives_new_identifiers(fake_igh):
    first = _system(fake_igh, _ventilator(fake_igh), [_duct(fake_igh)])
    fake_igh.solve_key = "document:component:2"
    other = _system(fake_igh, _ventilator(fake_igh), [_duct(fake_igh)])

    assert other.identifier != first.identifier
    assert other.ventilation_unit.identifier != first.ventilation_unit.identifier
    assert other.supply_ducting[0].identifier != first.supply_ducting[0].identifier


def test_default_ventilator_and_ducts_are_stable_and_derived_from_the_system(fake_igh):
    first, again = _system(fake_igh), _system(fake_igh)

    assert first.durable_dict() == again.durable_dict()
    assert first.supply_ducting[0].identifier != first.exhaust_ducting[0].identifier
    assert first.ventilation_unit.identifier != first.identifier


def test_the_system_owns_copies_and_never_renames_the_callers_ventilator(fake_igh):
    unit = Ventilator()  # -- Unnamed: the system names its own copy
    duct = _duct(fake_igh)

    system = _system(fake_igh, unit, [duct])

    assert unit.display_name == "_unnamed_ventilator_"
    assert system.ventilation_unit is not unit and system.ventilation_unit.display_name == "Sys"
    assert system.supply_ducting[0] is not duct and system.supply_ducting[0].identifier == duct.identifier


def test_a_saved_canvas_without_igh_still_runs():
    system = GHCompo_CreateVentSystem("Sys", "1", None, [], []).run()

    assert isinstance(system, PhVentilationSystem) and system.ventilation_unit is not None


# ---------------------------------------------------------------------------------------------------------------------
# -- Add Mech Systems


def test_every_output_hb_room_shares_one_read_only_system_and_the_inputs_stay_unchanged(fake_igh):
    system = _system(fake_igh, _ventilator(fake_igh))
    rooms = _rooms(3)
    before = [r.to_dict() for r in rooms]

    out = GHCompo_AddMechSystems(system, [], [], rooms).run()

    assert len(out) == 3 and _vent(out[0]).is_read_only
    assert all(_vent(r) is _vent(out[0]) for r in out)
    assert not system.is_read_only
    assert [r.to_dict() for r in rooms] == before
    assert all(r.properties.ph_hvac.host is r for r in out)  # -- Hosted by the returned HB Room


def test_a_none_branch_keeps_each_hb_rooms_system_and_still_adds_conditioning(fake_igh):
    rooms = GHCompo_AddMechSystems(_system(fake_igh), [], [], _rooms(2)).run()
    held = _vent(rooms[0])
    heater = PhHeatingDirectElectric()

    out = GHCompo_AddMechSystems(None, [heater], [], rooms).run()

    assert [_vent(r) for r in out] == [held, held] and all(_vent(r) is held for r in out)
    assert all(len(r.properties.ph_hvac.heating_systems) == 1 for r in out)


def test_a_system_without_a_ventilator_is_refused_naming_it_and_drops_no_hb_room():
    system = PhVentilationSystem()
    system.display_name = "Broken"
    rooms = _rooms(2)

    with pytest.raises(ValueError, match="'Broken' \\(.+\\) has no Ventilator.*'R0', 'R1'"):
        GHCompo_AddMechSystems(system, [], [], rooms).run()


def test_a_held_stale_copy_conflicts_with_its_edited_recompute(fake_igh):
    stale = GHCompo_AddMechSystems(_system(fake_igh, _ventilator(fake_igh, 0.8)), [], [], _rooms(1)).run()
    fresh_rooms = [Room.from_box("R9", 4, 4, 3, origin=Point3D(50, 0, 0))]
    fresh = GHCompo_AddMechSystems(_system(fake_igh, _ventilator(fake_igh, 0.9)), [], [], fresh_rooms).run()

    with pytest.raises(Exception, match="Two different Ventilation Systems.*ventilation_unit"):
        Model("m", stale + fresh).to_dict()


def test_an_unchanged_recompute_with_a_held_copy_saves_one_system(fake_igh):
    held = GHCompo_AddMechSystems(_system(fake_igh, _ventilator(fake_igh)), [], [], _rooms(1)).run()
    fresh_rooms = [Room.from_box("R9", 4, 4, 3, origin=Point3D(50, 0, 0))]
    fresh = GHCompo_AddMechSystems(_system(fake_igh, _ventilator(fake_igh)), [], [], fresh_rooms).run()

    data = json.loads(json.dumps(Model("m", held + fresh).to_dict()))

    assert len(data["properties"]["ph_hvac"]["ventilation_systems"]) == 1
