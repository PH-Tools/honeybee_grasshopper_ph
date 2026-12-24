# -*- coding: utf-8 -*-
"""Create, Add and Bldg Segment workers share Thermal Bridge collections between HB Rooms."""

from __future__ import annotations

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy_ph.construction.thermal_bridge import PhThermalBridge
from ladybug_geometry.geometry3d.line import LineSegment3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.building_segment import GHCompo_BuildingSegment
from honeybee_ph_rhino.gh_compo_io.tb_add import GHCompo_AddTBs
from honeybee_ph_rhino.gh_compo_io.tb_create import GHCompo_CreateTB


def _line(y: float) -> LineSegment3D:
    return LineSegment3D.from_end_points(Point3D(0, y, 0), Point3D(3, y, 0))


def _create(igh, count: int = 2, psi: float = 0.1) -> list[PhThermalBridge]:
    lines = [_line(i) for i in range(count)]
    return GHCompo_CreateTB(igh, lines, [], [psi] * count, [], [], []).run()


def _segment(igh, rooms):
    compo = GHCompo_BuildingSegment(
        igh, "S", 1, 1, None, [], [], None, None, "20C", "25C", "20C", rooms, False, None, "1"
    )
    return compo.run()[0]


def _rooms(count: int) -> list[Room]:
    return [Room.from_box("R{}".format(i), 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(count)]


def test_create_keeps_run_ids_across_solves_and_separates_components(fake_igh) -> None:
    first = _create(fake_igh)
    again = _create(fake_igh)
    assert [t.identifier for t in first] == [t.identifier for t in again]
    assert len({t.identifier for t in first}) == 2

    fake_igh.solve_key = "document:component:2"  # -- The next iteration of a tree input
    assert {t.identifier for t in _create(fake_igh)}.isdisjoint(t.identifier for t in first)
    fake_igh.solve_key = "document:other-component:1"
    assert {t.identifier for t in _create(fake_igh)}.isdisjoint(t.identifier for t in first)


def test_a_held_stale_run_conflicts_with_its_edit(fake_igh) -> None:
    """A Data Dam holding the solve before an edit meets the edited run under the same ID."""
    stale = _create(fake_igh, psi=0.1)
    current = _create(fake_igh, psi=0.2)
    rooms = _rooms(2)
    (held,) = GHCompo_AddTBs([rooms[0]], stale).run()
    (fresh,) = GHCompo_AddTBs([rooms[1]], current).run()

    with pytest.raises(ValueError, match="share the identifier"):
        _segment(fake_igh, [held, fresh])


def test_add_keeps_shared_rooms_sharing_and_leaves_inputs_unchanged(fake_igh) -> None:
    rooms = _segment(fake_igh, GHCompo_AddTBs(_rooms(3), _create(fake_igh)).run())
    first = rooms[0].properties.ph.thermal_bridges
    fake_igh.solve_key = "document:second-create:1"

    out = GHCompo_AddTBs(rooms, _create(fake_igh)).run()

    collections = [rm.properties.ph.thermal_bridges for rm in out]
    assert collections[0] is collections[1] is collections[2] and len(collections[0]) == 4
    assert rooms[0].properties.ph.thermal_bridges is first and len(first) == 2


def test_unchanged_unnamed_runs_gather_with_their_recompute(fake_igh) -> None:
    rooms = _rooms(2)
    (held,) = GHCompo_AddTBs([rooms[0]], _create(fake_igh)).run()
    (fresh,) = GHCompo_AddTBs([rooms[1]], _create(fake_igh)).run()

    out = _segment(fake_igh, [held, fresh])

    assert len(out[0].properties.ph.thermal_bridges) == 2


def test_add_skips_empty_items_and_refuses_other_values(fake_igh) -> None:
    (room,) = GHCompo_AddTBs(_rooms(1), _create(fake_igh, 1) + [None]).run()
    assert len(room.properties.ph.thermal_bridges) == 1

    with pytest.raises(TypeError, match="Expected a PhThermalBridge"):
        GHCompo_AddTBs(_rooms(1), _create(fake_igh, 1) + [0]).run()


def test_bldg_segment_gives_every_room_the_union_once(fake_igh) -> None:
    runs = _create(fake_igh, 3)
    rooms = _rooms(3)
    (a,) = GHCompo_AddTBs([rooms[0]], runs[:2]).run()
    (b,) = GHCompo_AddTBs([rooms[1]], runs[1:]).run()

    out = _segment(fake_igh, [a, b, rooms[2], None])

    collections = [rm.properties.ph.thermal_bridges for rm in out]
    assert len(out) == 3
    assert all(c is collections[0] for c in collections)
    assert len(collections[0]) == 3
    assert len(Model("M", out).to_dict()["properties"]["ph"]["thermal_bridges"]) == 3


def test_regather_after_local_addition_spreads_it(fake_igh) -> None:
    rooms = _segment(fake_igh, GHCompo_AddTBs(_rooms(2), _create(fake_igh, 1)).run())
    fake_igh.solve_key = "document:second-create:1"
    (b,) = GHCompo_AddTBs([rooms[1]], _create(fake_igh, 1)).run()

    before = Model.from_dict(Model("M", [rooms[0], b]).to_dict())
    assert [len(rm.properties.ph.thermal_bridges) for rm in before.rooms] == [1, 2]

    after = _segment(fake_igh, [rooms[0], b])
    assert [len(rm.properties.ph.thermal_bridges) for rm in after] == [2, 2]


def test_subset_addition_after_bldg_segment_saves_both_memberships(fake_igh) -> None:
    """GH #118: gather R1 on both HB Rooms, add R2 to one of them, and save without gathering again."""
    r1, r2 = _create(fake_igh)
    room_a, room_b = _rooms(2)
    (room_a,) = GHCompo_AddTBs([room_a], [r1]).run()
    room_a, room_b = _segment(fake_igh, [room_a, room_b])
    (room_b,) = GHCompo_AddTBs([room_b], [r2]).run()

    reloaded = Model.from_dict(Model("M", [room_a, room_b]).to_dict())

    runs = [set(rm.properties.ph.thermal_bridges) for rm in reloaded.rooms]
    assert runs == [{r1.identifier}, {r1.identifier, r2.identifier}]
