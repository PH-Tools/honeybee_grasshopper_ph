# -*- coding: utf-8 -*-
"""SHW creators give stable identifiers; Apply SHW System shares one read-only system.

https://github.com/PH-Tools/honeybee_ph/issues/213
"""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from ladybug_geometry.geometry3d.line import LineSegment3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee_ph_rhino.gh_compo_io.shw.apply_shw import GHCompo_ApplySHWSys
from honeybee_ph_rhino.gh_compo_io.shw.create_heater import GHCompo_CreateSHWHeater
from honeybee_ph_rhino.gh_compo_io.shw.create_pipe_branches import GHCompo_CreateSHWBranchPipes
from honeybee_ph_rhino.gh_compo_io.shw.create_pipe_fixtures import GHCompo_CreateSHWFixturePipes
from honeybee_ph_rhino.gh_compo_io.shw.create_pipe_trunks import GHCompo_CreateSHWTrunkPipes
from honeybee_ph_rhino.gh_compo_io.shw.create_recirc_pipes import GHCompo_CreateSHWRecircPipes
from honeybee_ph_rhino.gh_compo_io.shw.create_system import GHCompo_CreateSHWSystem
from honeybee_ph_rhino.gh_compo_io.shw.create_tank import GHCompo_CreateSHWTank


def _line(length: float = 3.0, y: float = 0.0) -> LineSegment3D:
    return LineSegment3D.from_end_points(Point3D(0, y, 0), Point3D(length, y, 0))


def _tank(igh=None):
    return GHCompo_CreateSHWTank(None, "Tank", None, None, None, None, None, None, None, None, igh).run()


def _heater(igh, inputs=None, type_id="1"):
    return GHCompo_CreateSHWHeater(igh, type_id, inputs or {}).run()


def _fixtures(igh, count=4):
    lines = [_line(1.0, y) for y in range(count)]
    return GHCompo_CreateSHWFixturePipes(igh, [], [], [], lines, []).run()


def _branches(igh, fixtures):
    return GHCompo_CreateSHWBranchPipes(igh, fixtures, [], [], [], [_line()], []).run()


def _trunks(igh, branches):
    return GHCompo_CreateSHWTrunkPipes(igh, branches, [], [], [], [], [], [_line()], []).run()


def _recirc(igh):
    return GHCompo_CreateSHWRecircPipes(igh, [_line(2.0)], [], [], [], [], [], [], [], []).run()


def _system(igh, num_taps=None):
    trunks = _trunks(igh, _branches(igh, _fixtures(igh)))
    tank = _tank(igh)
    return GHCompo_CreateSHWSystem(
        igh, "DHW", tank, None, None, None, [_heater(igh)], trunks, num_taps, _recirc(igh)
    ).run()


def _rooms(count: int) -> list[Room]:
    return [Room.from_box(f"R{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(count)]


def _hw(room: Room):
    return room.properties.ph_hvac.hot_water_system


# ---------------------------------------------------------------------------------------------------------------------
# -- Creators


def test_an_unchanged_recompute_gives_the_same_system_and_children(fake_igh):
    first, again = _system(fake_igh), _system(fake_igh)

    assert first.durable_dict() == again.durable_dict()
    assert first.number_tap_points == 4
    assert first.total_recirc_pipe_length == pytest.approx(2.0)


def test_an_edited_recompute_conflicts_with_a_held_copy(fake_igh):
    held = GHCompo_ApplySHWSys(_system(fake_igh), _rooms(2)).run()
    edited = GHCompo_ApplySHWSys(_system(fake_igh, num_taps=6), _rooms(1)).run()

    with pytest.raises(ValueError, match="Two different Hot Water Systems.*number_tap_points"):
        Model("m", held + edited).properties.ph_hvac.hot_water_systems


def test_two_components_make_two_systems(fake_igh):
    first = _system(fake_igh)
    fake_igh.solve_key = "document:other-component:1"
    second = _system(fake_igh)

    assert first.identifier != second.identifier
    assert first.tank_1.identifier != second.tank_1.identifier


def test_pipe_components_name_every_pipe_and_segment_from_the_solve(fake_igh):
    (trunk,) = _trunks(fake_igh, _fixtures(fake_igh, 2))  # -- Bare fixtures get a Branch made here

    again = _trunks(fake_igh, _fixtures(fake_igh, 2))[0]
    assert trunk.to_dict() == again.to_dict()
    ids = [trunk.identifier, trunk.pipe_element.identifier, trunk.branches[0].identifier]
    ids += [s.identifier for s in trunk.pipe_element.segments]
    ids += [f.identifier for f in trunk.branches[0].fixtures]
    assert len(set(ids)) == len(ids) == 6


def test_the_system_owns_copies_and_leaves_its_inputs_editable(fake_igh):
    tank = _tank(fake_igh)
    heater = _heater(fake_igh)
    trunks = _trunks(fake_igh, _branches(fake_igh, _fixtures(fake_igh)))
    system = GHCompo_CreateSHWSystem(fake_igh, "DHW", tank, None, None, None, [heater], trunks, None, []).run()

    rooms = GHCompo_ApplySHWSys(system, _rooms(1)).run()

    assert _hw(rooms[0]).tank_1 is not tank and system.tank_1 is not tank
    assert list(system.heaters)[0] is not heater
    tank.storage_capacity = 100.0
    heater.percent_coverage = 0.5
    trunks[0].branches[0].fixtures.append(trunks[0].branches[0].fixtures[0].duplicate())
    assert system.tank_1.storage_capacity == 300 and _hw(rooms[0]).tank_1.storage_capacity == 300
    assert list(system.heaters)[0].percent_coverage == 1.0
    assert system.number_tap_points == 4


def test_a_saved_tank_component_without_igh_still_runs():
    assert _tank().identifier != _tank().identifier


def test_a_heater_keeps_a_given_zero_or_false(fake_igh):
    heater = _heater(fake_igh, {"percent_coverage": 0.0, "in_conditioned_space": False})

    assert heater.percent_coverage == 0.0
    assert heater.in_conditioned_space is False
    assert heater.display_name == heater.identifier  # -- Not a random default


@pytest.mark.parametrize("type_id", ["5", "7"])
@pytest.mark.parametrize(
    "cop, ratio, stored",
    [
        (None, None, (None, None)),
        (4.0, None, (4.0, 0.25)),
        ("", 0.25, (4.0, 0.25)),
        (4.0, "None", (4.0, 0.25)),  # -- A null item, as Grasshopper passes it on
        # -- Both typed: kept as typed if one is the rounded inverse of the other
        (4.11, 0.24, (4.11, 0.24)),
        (1.7, 0.58, (1.7, 0.58)),
    ],
)
def test_the_cop_and_the_performance_ratio_of_a_heater_are_the_inverse_of_each_other(
    fake_igh, type_id, cop, ratio, stored
):
    heater = _heater(fake_igh, {"annual_COP": cop, "total_system_perf_ratio": ratio}, type_id)

    assert (heater.annual_COP, heater.total_system_perf_ratio) == stored


@pytest.mark.parametrize("type_id", ["5", "7"])
@pytest.mark.parametrize(
    "inputs, message",
    [
        ({"annual_COP": 4.0, "total_system_perf_ratio": 0.4}, "'annual_COP'.*'total_system_perf_ratio'.*do not agree"),
        ({"annual_COP": 0.0}, "'annual_COP' must be greater than 0"),
        ({"total_system_perf_ratio": -0.4}, "'total_system_perf_ratio' must be greater than 0"),
    ],
)
def test_a_cop_or_a_performance_ratio_of_a_heater_that_cannot_be_is_refused(fake_igh, type_id, inputs, message):
    with pytest.raises(ValueError, match=message):
        _heater(fake_igh, inputs, type_id)


def test_the_energy_factor_of_a_heater_has_no_part_in_the_performance_ratio(fake_igh):
    heater = _heater(fake_igh, {"annual_COP": 4.0, "annual_energy_factor": 3.57}, "7")

    assert (heater.annual_COP, heater.total_system_perf_ratio, heater.annual_energy_factor) == (4.0, 0.25, 3.57)


def test_an_explicit_zero_tap_count_is_kept(fake_igh):
    assert _system(fake_igh, num_taps=0).number_tap_points == 0
    assert _system(fake_igh, num_taps=None).number_tap_points == 4


# ---------------------------------------------------------------------------------------------------------------------
# -- Apply SHW System


def test_apply_shares_one_read_only_system_and_writes_it_once(fake_igh):
    system = _system(fake_igh)

    rooms = GHCompo_ApplySHWSys(system, _rooms(3)).run()

    assert all(_hw(r) is _hw(rooms[0]) for r in rooms)
    assert _hw(rooms[0]).is_read_only and not system.is_read_only
    assert all(r.properties.ph_hvac.host is r for r in rooms)  # -- Hosted by the returned HB Room
    data = json.loads(json.dumps(Model("m", rooms).to_dict()))
    assert len(data["properties"]["ph_hvac"]["hot_water_systems"]) == 1
    reloaded = Model.from_dict(data)
    assert _hw(reloaded.rooms[0]) is _hw(reloaded.rooms[2])
    assert sum(s.number_tap_points for s in reloaded.properties.ph_hvac.hot_water_systems) == 4


def test_apply_keeps_existing_energy_service_hot_water_and_adds_one_when_missing(fake_igh):
    rooms = _rooms(2)
    rooms[0].properties.energy.absolute_service_hot_water(5.0)
    before = rooms[0].properties.energy.service_hot_water.to_dict()

    out = GHCompo_ApplySHWSys(_system(fake_igh), rooms).run()

    assert out[0].properties.energy.service_hot_water.to_dict() == before
    assert out[1].properties.energy.service_hot_water is not None
    assert rooms[1].properties.energy.service_hot_water is None  # -- The input HB Room is unchanged


def test_apply_without_a_system_returns_the_hb_rooms_unchanged():
    rooms = _rooms(2)

    assert GHCompo_ApplySHWSys(None, rooms).run() is rooms


# ---------------------------------------------------------------------------------------------------------------------
# -- Review round 1


def test_an_unnamed_system_has_the_same_name_on_every_recompute(fake_igh):
    build = lambda: GHCompo_CreateSHWSystem(fake_igh, None, None, None, None, None, [], [], 2, []).run()

    assert build().durable_dict() == build().durable_dict()


def test_pipe_segment_identifiers_follow_geometry_not_dict_order(fake_igh):
    from honeybee_phhvac.hot_water_piping import PhHvacPipeElement, PhHvacPipeSegment

    from honeybee_ph_rhino.gh_compo_io.shw._pipe_identifiers import name_pipe_element

    def element(order):
        e = PhHvacPipeElement()
        for y in order:
            e.add_segment(PhHvacPipeSegment(_line(1.0, y)))
        return name_pipe_element(e, fake_igh, "fixture:0")

    assert element([0, 1, 2]).to_dict() == element([2, 0, 1]).to_dict()


def test_a_bare_fixture_never_joins_the_callers_branch(fake_igh):
    branches = _branches(fake_igh, _fixtures(fake_igh, 2))
    bare = _fixtures(fake_igh, 1)
    inputs = branches + bare

    _trunks(fake_igh, inputs)
    _trunks(fake_igh, inputs)

    assert len(branches[0].fixtures) == 2


def test_fixtures_or_branches_given_straight_to_the_system_are_stable(fake_igh):
    build = lambda: GHCompo_CreateSHWSystem(
        fake_igh, "DHW", None, None, None, None, [], _fixtures(fake_igh, 2), None, []
    ).run()

    assert build().durable_dict() == build().durable_dict()


def test_a_tank_keeps_given_zeros(fake_igh):
    tank = GHCompo_CreateSHWTank(0, "T", None, None, 0.0, None, 0.0, None, 0.0, None, fake_igh).run()

    assert str(tank.tank_type).startswith("0")
    assert (tank.standby_losses, tank.standby_fraction, tank.room_temp) == (0.0, 0.0, 0.0)


# ---------------------------------------------------------------------------------------------------------------------
# -- Review round 2


def test_a_none_pipe_name_is_the_same_on_every_recompute(fake_igh):
    build = lambda: GHCompo_CreateSHWFixturePipes(fake_igh, [None], [], [], [_line()], []).run()[0]

    assert build().to_dict() == build().to_dict()


def test_returned_pipes_never_alias_their_input_fixtures(fake_igh):
    fixtures = _fixtures(fake_igh, 1)
    (branch,) = _branches(fake_igh, fixtures)
    (trunk,) = _trunks(fake_igh, fixtures)

    branch.fixtures[0].display_name = "edited"
    trunk.branches[0].fixtures[0].display_name = "edited too"

    assert fixtures[0].display_name == "_unnamed_fixture_"


def test_a_tank_keeps_a_given_zero_quantity_and_volume(fake_igh):
    tank = GHCompo_CreateSHWTank(None, "T", 0, None, None, 0.0, None, None, None, None, fake_igh).run()

    assert (tank.quantity, tank.storage_capacity) == (0, 0.0)


# ---------------------------------------------------------------------------------------------------------------------
# -- Review round 3


def test_bare_fixtures_get_their_own_branch_and_an_input_branch_keeps_its_fixtures(fake_igh):
    branches = _branches(fake_igh, _fixtures(fake_igh, 2))
    fake_igh.solve_key = "document:fixtures:1"
    bare = _fixtures(fake_igh, 1)

    (trunk,) = _trunks(fake_igh, branches + bare)

    assert [len(b.fixtures) for b in trunk.branches] == [2, 1]
    assert trunk.branches[0].to_dict() == branches[0].to_dict()


def test_an_empty_tank_type_takes_the_default(fake_igh):
    assert str(GHCompo_CreateSHWTank("", "T", None, None, None, None, None, None, None, None, fake_igh).run().tank_type)
