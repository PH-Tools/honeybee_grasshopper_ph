# -*- coding: utf-8 -*-
"""Create Foundation keeps a typed 0 and a stable identifier; Add Foundations shares one read-only Foundation."""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph import foundations
from honeybee_ph_utils.read_only import ReadOnlyError
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.foundations_add import GHCompo_AddFoundations
from honeybee_ph_rhino.gh_compo_io.foundations_create import GHCompo_CreateFoundations, get_component_inputs


def _rooms(count: int) -> list[Room]:
    return [Room.from_box(f"R{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(count)]


def _create(igh, type_number, **values):
    inputs = {"_display_name": values.pop("_display_name", None)}
    inputs.update(values)
    return GHCompo_CreateFoundations(igh, type_number, inputs).run()


# ---------------------------------------------------------------------------------------------------------------------
# -- Create Foundation


def _numeric_inputs():
    """Every numeric input of every Foundation type, with its type number."""
    for type_number in ("1", "2", "3", "4"):
        for component_input in get_component_inputs(type_number).values():
            if component_input.name not in ("_display_name", "perim_insulation_position"):
                yield type_number, component_input.name


@pytest.mark.parametrize("type_number, name", list(_numeric_inputs()))
def test_a_typed_zero_is_a_value_and_a_missing_input_keeps_the_default(fake_igh, type_number, name):
    default = getattr(_create(fake_igh, type_number), name)

    assert getattr(_create(fake_igh, type_number, **{name: 0.0}), name) == 0.0
    assert getattr(_create(fake_igh, type_number, **{name: None}), name) == default
    assert getattr(_create(fake_igh, type_number, **{name: ""}), name) == default


def test_unit_conversion_still_runs(fake_igh):
    slab = _create(fake_igh, "3", floor_slab_exposed_perimeter_m="10 FT", floor_slab_area_m2="0 FT2")
    assert slab.floor_slab_exposed_perimeter_m == pytest.approx(3.048)
    assert slab.floor_slab_area_m2 == 0.0


def test_the_identifier_is_stable_across_solves_and_distinct_per_component_or_iteration(fake_igh):
    first = _create(fake_igh, "3", floor_slab_area_m2=100.0)
    again = _create(fake_igh, "3", floor_slab_area_m2=120.0)
    assert again.identifier == first.identifier
    assert again.display_name == first.display_name  # -- The default name is stable too

    fake_igh.solve_key = "document:component:2"
    assert _create(fake_igh, "3").identifier != first.identifier
    fake_igh.solve_key = "document:other_component:1"
    assert _create(fake_igh, "3").identifier != first.identifier


def test_documented_type_labels_and_a_zero_name_are_accepted(fake_igh):
    slab = _create(fake_igh, "3-Slab on Grade", _display_name=0.0)
    assert isinstance(slab, foundations.PhSlabOnGrade) and slab.display_name == "0.0"


# ---------------------------------------------------------------------------------------------------------------------
# -- Add Foundations


def test_an_input_that_is_not_a_foundation_is_refused_by_name(fake_igh):
    with pytest.raises(TypeError, match="PhFoundation"):
        GHCompo_AddFoundations(fake_igh, ["slab"], _rooms(1)).run()


def test_every_output_room_shares_one_read_only_foundation_and_inputs_stay_unchanged(fake_igh):
    slab = _create(fake_igh, "3", _display_name="Slab", floor_slab_area_m2=100.0)
    rooms = _rooms(3)

    out = GHCompo_AddFoundations(fake_igh, [slab, None], rooms).run()

    held = [rm.properties.ph.ph_foundations for rm in out]
    assert all(len(h) == 1 and h[0] is held[0][0] for h in held)
    assert held[0][0].is_read_only and not slab.is_read_only
    assert all(rm.properties.ph.ph_foundations == [] for rm in rooms)  # -- Inputs and bypasses unchanged
    with pytest.raises(ReadOnlyError, match="duplicate"):
        held[0][0].floor_slab_area_m2 = 1.0

    slab.floor_slab_area_m2 = 1.0  # -- The upstream object stays editable and never reaches the outputs
    assert held[0][0].floor_slab_area_m2 == 100.0


def test_a_held_stale_foundation_conflicts_with_its_recompute(fake_igh):
    stale = _create(fake_igh, "3", floor_slab_area_m2=100.0)
    current = _create(fake_igh, "3", floor_slab_area_m2=120.0)
    rooms = GHCompo_AddFoundations(fake_igh, [stale], _rooms(1)).run()

    with pytest.raises(ValueError, match="share the identifier"):
        GHCompo_AddFoundations(fake_igh, [current], rooms).run()

    a = GHCompo_AddFoundations(fake_igh, [stale], _rooms(1)).run()
    b = GHCompo_AddFoundations(fake_igh, [current], _rooms(2)[1:]).run()
    with pytest.raises(Exception, match="share the identifier"):
        Model("m", a + b).to_dict()


def test_a_slab_on_the_ground_floor_is_one_interface_through_hbjson(fake_igh):
    slab = _create(fake_igh, "3", floor_slab_area_m2=100.0)
    ground = GHCompo_AddFoundations(fake_igh, [slab], _rooms(2)).run()
    upper = Room.from_box("Upper", 4, 4, 3, origin=Point3D(0, 0, 3))
    model = Model("m", ground + [upper])

    loaded = Model.from_dict(json.loads(json.dumps(model.to_dict())))
    assert [f.identifier for f in loaded.properties.ph.foundations] == [slab.identifier]
    assert loaded.rooms[0].properties.ph.ph_foundations[0] is loaded.rooms[1].properties.ph.ph_foundations[0]
    assert loaded.rooms[2].properties.ph.ph_foundations == []
    assert isinstance(loaded.rooms[0].properties.ph.ph_foundations[0], foundations.PhSlabOnGrade)
