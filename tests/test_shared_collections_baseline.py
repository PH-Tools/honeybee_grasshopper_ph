# -*- coding: utf-8 -*-
"""v1 failures that shared collections v2 must fix, recorded before any change.

Each test states the intended v2 behavior and is marked ``xfail(strict=True)``
against the phase that owns the fix. When that phase lands, the test passes,
strict xfail fails the run, and the phase removes the marker.

Umbrella: https://github.com/PH-Tools/honeybee_ph/issues/199
"""

from __future__ import annotations

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy_ph.construction.thermal_bridge import PhThermalBridge
from ladybug_geometry.geometry3d.line import LineSegment3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.building_segment import GHCompo_BuildingSegment
from honeybee_ph_rhino.gh_compo_io.tb_add import GHCompo_AddTBs


def _run(identifier: str, y: float) -> PhThermalBridge:
    run = PhThermalBridge(identifier, LineSegment3D.from_end_points(Point3D(0, y, 0), Point3D(3, y, 0)))
    run.psi_value = 0.10
    return run


def _segment(igh, rooms):
    compo = GHCompo_BuildingSegment(
        igh, "S", 1, 1, None, [], [], None, None, "20C", "25C", "20C", rooms, False, None, "1"
    )
    return compo.run()[0]


@pytest.mark.xfail(
    strict=True,
    raises=ValueError,
    reason="v1: a run added to one Room after Bldg Segment conflicts with its sibling (GH #118). Fixed in phase 01.",
)
def test_subset_addition_after_bldg_segment_saves_both_memberships(fake_igh) -> None:
    """GH #118: Add R1 to A, group A+B, add R2 to B only, rejoin. Expect A→{R1}, B→{R1,R2}."""
    room_a = Room.from_box("A", 4, 4, 3)
    room_b = Room.from_box("B", 4, 4, 3, origin=Point3D(6, 0, 0))

    (room_a,) = GHCompo_AddTBs([room_a], [_run("R1", 0)]).run()
    room_a, room_b = _segment(fake_igh, [room_a, room_b])
    (room_b,) = GHCompo_AddTBs([room_b], [_run("R2", 1)]).run()

    model = Model("baseline", [room_a, room_b])
    model.properties.ph.to_dict()  # v1 raises the segment conflict here; Honeybee re-wraps it as Exception.

    reloaded = Model.from_dict(model.to_dict())
    runs = {r.identifier: set(r.properties.ph.thermal_bridges) for r in reloaded.rooms}
    assert runs == {"A": {"R1"}, "B": {"R1", "R2"}}
