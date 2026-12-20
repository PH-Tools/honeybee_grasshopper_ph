# -*- coding: utf-8 -*-
"""Contract and regression tests for ``GHCompo_BuildingSegment`` (#109)."""

from __future__ import annotations

from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.properties.room import RoomPhProperties
from honeybee_ph.site import Site

from honeybee_ph_rhino.gh_compo_io.building_segment import GHCompo_BuildingSegment


def test_building_segment_run_populates_all_fields_and_round_trips(fake_igh) -> None:
    """All 14 component-owned fields copy cleanly onto BldgSegment and round-trip via HBJSON."""
    hb_room = Room.from_box("Zone_1", 5.0, 4.0, 3.0)
    site = Site()

    compo = GHCompo_BuildingSegment(
        fake_igh,
        "Tower_A",
        4,
        24,
        site,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "18C",
        [hb_room],
        True,
        None,
        "2",
        True,
    )
    rooms_out, seg_out = compo.run()

    assert len(rooms_out) == 1
    assert rooms_out[0] is not hb_room
    room_ph: RoomPhProperties = rooms_out[0].properties.ph
    assert room_ph.ph_bldg_segment is seg_out

    assert seg_out.display_name == "Tower_A"
    assert seg_out.num_floor_levels == 4
    assert seg_out.num_dwelling_units == 24
    assert seg_out.site is site
    assert seg_out.mech_room_temp == 18.0
    assert seg_out.non_combustible_materials is True
    assert seg_out.set_points.winter == 20.0
    assert seg_out.set_points.summer == 25.0
    assert seg_out.set_points.mechanical_cooling is True
    assert seg_out.wind_exposure_type.number == 2

    restored = BldgSegment.from_dict(seg_out.to_dict())
    assert restored.display_name == "Tower_A"
    assert restored.num_floor_levels == 4
    assert restored.num_dwelling_units == 24
    assert restored.set_points.mechanical_cooling is True
    assert restored.non_combustible_materials is True


def test_building_segment_legacy_16_arg_positional_call(fake_igh) -> None:
    """Saved .gh components calling GHCompo_BuildingSegment with 16 positional args keep working."""
    hb_room = Room.from_box("Legacy_Room", 4.0, 4.0, 3.0)
    compo = GHCompo_BuildingSegment(
        fake_igh,
        "Legacy_Seg",
        2,
        6,
        None,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "20C",
        [hb_room],
        False,
        None,
        "1",
    )
    rooms_out, seg_out = compo.run()

    assert len(rooms_out) == 1
    assert seg_out.display_name == "Legacy_Seg"
    assert seg_out.set_points.mechanical_cooling is False


def test_building_segment_tolerates_new_upstream_attributes(fake_igh, monkeypatch) -> None:
    """Adding a new field to ``honeybee_ph.bldg_segment.BldgSegment`` must never crash the worker (#109)."""
    orig_init = BldgSegment.__init__

    def _patched_init(self) -> None:
        orig_init(self)
        self.future_upstream_attr = "upstream-default"

    monkeypatch.setattr(BldgSegment, "__init__", _patched_init)

    compo = GHCompo_BuildingSegment(
        fake_igh,
        "Future_Proof",
        1,
        1,
        None,
        [],
        [],
        None,
        None,
        "20C",
        "25C",
        "20C",
        [],
    )
    _, seg_out = compo.run()

    assert seg_out.display_name == "Future_Proof"
    assert seg_out.future_upstream_attr == "upstream-default"
