# -*- coding: utf-8 -*-
"""Bldg Segment shares one read-only Building Segment, stable across solves, without touching its inputs."""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.lib.programtypes import office_program
from honeybee_energy_ph.properties.load.people import PhDwellings
from honeybee_ph.site import Site
from honeybee_ph_utils.read_only import ReadOnlyError, is_read_only
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.building_segment import GHCompo_BuildingSegment
from honeybee_ph_rhino.gh_compo_io.program.set_res_program import GHCompo_CreatePHProgramSingleFamilyHome


def _rooms(count: int, prefix: str = "R") -> list[Room]:
    return [Room.from_box(f"{prefix}{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(count)]


def _solve(igh, rooms, name="Block", site=None, summer_ventilation=4, is_certified=True):
    """Run Bldg Segment with its current 18 inputs, the summer bypass given the old way, as a number."""
    compo = GHCompo_BuildingSegment(
        igh,
        name,
        2,
        6,
        site,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "20C",
        rooms,
        False,
        summer_ventilation,
        "1",
        False,
        is_certified,
    )
    return compo.run()


def test_every_output_room_shares_one_read_only_segment_and_inputs_stay_unchanged(fake_igh):
    rooms = _rooms(3)
    input_segments = [rm.properties.ph.ph_bldg_segment for rm in rooms]
    site = Site()
    site.display_name = "Upstream climate"

    rooms_out, segment = _solve(fake_igh, rooms, site=site)

    assert all(rm.properties.ph.ph_bldg_segment is segment for rm in rooms_out)
    assert segment.is_read_only
    assert segment.summer_ventilation.summer_bypass_mode.number == 4
    # -- The inputs keep their own segments, and the upstream Site stays editable and unshared
    assert [rm.properties.ph.ph_bldg_segment for rm in rooms] == input_segments
    assert not is_read_only(site) and segment.site is not site
    site.display_name = "Edited upstream"
    assert segment.site.display_name == "Upstream climate"


def test_the_segment_identifier_is_stable_across_solves_and_distinct_per_component_or_iteration(fake_igh):
    _, first = _solve(fake_igh, _rooms(1))
    _, again = _solve(fake_igh, _rooms(1))
    assert first.identifier == again.identifier

    fake_igh.solve_key = "document:component:2"  # -- The next branch of a data tree
    _, other_branch = _solve(fake_igh, _rooms(1))
    fake_igh.solve_key = "document:other-component:1"
    _, other_component = _solve(fake_igh, _rooms(1))
    assert len({first.identifier, other_branch.identifier, other_component.identifier}) == 3


def test_a_held_stale_segment_conflicts_with_its_recompute(fake_igh):
    """A Data Dam holding an old solve meets the edited recompute under one identifier and is refused."""
    rooms = _rooms(2)
    held_rooms, _ = _solve(fake_igh, rooms[:1] + rooms[1:], name="Block")
    new_rooms, _ = _solve(fake_igh, rooms, name="Block, renamed")
    new_rooms[1].identifier = "Moved_copy"  # -- Only the segment conflicts, not the HB Room identifiers

    with pytest.raises(Exception, match="Two different Building Segments share the identifier"):
        Model("M", held_rooms[:1] + new_rooms[1:]).to_dict()


def test_a_room_given_twice_is_refused(fake_igh):
    (room,) = _rooms(1)
    with pytest.raises(ValueError, match="input more than once: 'R0'"):
        _solve(fake_igh, [room, room.duplicate()])


def test_branches_into_two_climates_keep_their_own_configurations(fake_igh):
    """One group, branched into two climates and edited on one branch, never changes the other branch."""
    rooms, base = _solve(fake_igh, _rooms(2))

    fake_igh.solve_key = "document:cold:1"
    cold_site = Site()
    cold_site.climate.monthly_temps.air_temps.january = -10.0
    cold_rooms, cold = _solve(fake_igh, rooms, site=cold_site)
    fake_igh.solve_key = "document:warm:1"
    warm_rooms, warm = _solve(fake_igh, rooms, site=Site())

    # -- A script on the cold branch cannot edit in place
    with pytest.raises(ReadOnlyError):
        cold_rooms[0].properties.ph.ph_bldg_segment.site.climate.monthly_temps.air_temps.january = 5.0

    # -- It edits a copy and assigns it to its group; the warm branch and the input are unchanged
    edited = cold.duplicate()
    edited.num_dwelling_units = 9
    edited = edited.as_read_only()
    for rm in cold_rooms:
        rm.properties.ph.ph_bldg_segment = edited
    assert all(rm.properties.ph.ph_bldg_segment is edited for rm in cold_rooms)
    assert all(rm.properties.ph.ph_bldg_segment is warm for rm in warm_rooms)
    assert all(rm.properties.ph.ph_bldg_segment is base for rm in rooms)
    assert warm.site.climate.monthly_temps.air_temps.january != -10.0

    # -- Transformed and saved twice, each branch keeps its own segment, values and links
    for branch, segment, january, dwellings in ((cold_rooms, edited, -10.0, 9), (warm_rooms, warm, None, 6)):
        model = Model("M", [rm.duplicate() for rm in branch])
        model.move(Point3D(10, 0, 0) - Point3D())
        for _ in range(2):
            model = Model.from_dict(json.loads(json.dumps(model.to_dict())))
            restored = [rm.properties.ph.ph_bldg_segment for rm in model.rooms]
            assert all(seg is restored[0] for seg in restored) and restored[0].is_read_only
            assert [rm.identifier for rm in model.rooms] == [rm.identifier for rm in branch]
            assert restored[0].identifier == segment.identifier
            assert restored[0].num_dwelling_units == dwellings
            if january is not None:
                assert restored[0].site.climate.monthly_temps.air_temps.january == january


def test_a_reordered_tree_never_gives_two_groups_one_identifier(fake_igh):
    """A Data Dam holds group A from iteration 1; after a reorder group B solves at iteration 1."""
    held_rooms, held = _solve(fake_igh, _rooms(1, "A"))
    fresh_rooms, fresh = _solve(fake_igh, _rooms(1, "B"))

    assert held.identifier != fresh.identifier
    assert len(Model("M", held_rooms + fresh_rooms).properties.ph.bldg_segments) == 2


def test_regenerated_room_identifiers_keep_the_segment_identifier(fake_igh):
    """HB Room components make new identifiers on each recompute but keep the names."""
    first = _rooms(2)
    again = [Room.from_box(f"R{i}_regenerated", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(2)]
    for old, new in zip(first, again):
        new.display_name = old.display_name
    _, held = _solve(fake_igh, first)
    _, fresh = _solve(fake_igh, again, name="Block, renamed")
    assert held.identifier == fresh.identifier and not held.has_same_configuration(fresh)


def test_non_ascii_room_names_give_a_stable_identifier(fake_igh):
    rooms = _rooms(1)
    rooms[0].display_name = "Küche Süd"
    _, a = _solve(fake_igh, rooms)
    _, b = _solve(fake_igh, rooms)
    assert a.identifier == b.identifier


def test_a_dwelling_with_its_appliances_outside_the_segment_gives_a_warning(fake_igh):
    """The basement, R0, has the appliances of the dwelling: https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/220"""
    dwelling, rooms = PhDwellings(1), _rooms(3)
    for room in rooms:
        room.properties.energy.program_type = office_program
        room.properties.energy.people = room.properties.energy.people.duplicate()
        room.properties.energy.people.properties.ph.dwellings = dwelling
    ((basement, *house),) = GHCompo_CreatePHProgramSingleFamilyHome(fake_igh, rooms).run().Branches
    fake_igh.warnings.clear()

    _solve(fake_igh, [basement, *house])
    _solve(fake_igh, [basement], is_certified=False)
    _solve(fake_igh, _rooms(2))
    assert fake_igh.warnings == []

    _solve(fake_igh, house)
    (message,) = fake_igh.warnings
    assert "HB Rooms: 'R1', 'R2' are on one of its HB Rooms outside" in message
    assert "PhFridgeFreezer" in message
