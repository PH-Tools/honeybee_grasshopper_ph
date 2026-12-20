# -*- coding: utf-8 -*-
"""Contract and regression tests for ``GHCompo_SetProjectData`` (#108)."""

from __future__ import annotations

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.team import ProjectTeam, ProjectTeamMember
from PHX.from_HBJSON.create_project import get_project_data_from_hb_model
from PHX.to_METr_JSON.metr_schemas import _PhxProjectData as metr_project_data
from PHX.to_WUFI_XML.xml_schemas import _PhxProjectData as wufi_project_data

from honeybee_ph_rhino.gh_compo_io.building_set_project_data import GHCompo_SetProjectData


def _make_model_with_team() -> Model:
    hb_room = Room.from_box("Zone_1", 5.0, 4.0, 3.0)
    hb_model = Model("Project_Model", [hb_room])
    team = hb_model.properties.ph.team
    team.project_name = "Existing Passive House"
    team.year_constructed = 1985
    team.owner_is_client = True
    team.customer = ProjectTeamMember("Alice Client", "1 Main St", "Brooklyn", "11201", "555-0100", "alice@example.com")
    team.building = ProjectTeamMember("Site A", "2 Oak Ave", "Brooklyn", "11201")
    team.owner = ProjectTeamMember("Bob Owner", "3 Pine Rd", "Brooklyn", "11201")
    team.designer = ProjectTeamMember("Carol Architect", "4 Elm St", "Brooklyn", "11201", _license_number="RA-12345")
    team.user_data = {"source": "upstream"}
    return hb_model


def test_set_project_data_returns_none_without_model(fake_igh) -> None:
    """Missing model returns None without error."""
    compo = GHCompo_SetProjectData(fake_igh, None, None, None, None, None)
    assert compo.run() is None


def test_set_project_data_legacy_6_arg_preserves_team_metadata_and_round_trips(fake_igh) -> None:
    """Saved .gh 6-positional-arg calls preserve project_name, year_constructed, owner_is_client, and other members (#108)."""
    hb_model = _make_model_with_team()
    new_customer = ProjectTeamMember("Dana Updated", "99 New St", "Queens", "11101")

    compo = GHCompo_SetProjectData(fake_igh, new_customer, None, None, None, hb_model)
    model_out = compo.run()

    assert model_out is not None
    assert model_out is not hb_model
    team_out = model_out.properties.ph.team
    assert team_out.customer.name == "Dana Updated"
    assert team_out.building.name == "Site A"
    assert team_out.owner.name == "Bob Owner"
    assert team_out.designer.name == "Carol Architect"
    assert team_out.designer.license_number == "RA-12345"
    assert team_out.project_name == "Existing Passive House"
    assert team_out.year_constructed == 1985
    assert team_out.owner_is_client is True
    assert team_out.user_data == {"source": "upstream"}

    restored = Model.from_dict(model_out.to_dict())
    restored_team = restored.properties.ph.team
    assert restored_team.project_name == "Existing Passive House"
    assert restored_team.year_constructed == 1985
    assert restored_team.owner_is_client is True
    assert restored_team.customer.name == "Dana Updated"


def test_set_project_data_explicit_none_preserves_existing_values(fake_igh) -> None:
    """Blank Grasshopper inputs (None) must preserve existing team values rather than resetting defaults (#108)."""
    hb_model = _make_model_with_team()

    compo = GHCompo_SetProjectData(
        fake_igh,
        None,
        None,
        None,
        None,
        hb_model,
        None,
        None,
        None,
    )
    model_out = compo.run()

    assert model_out is not None
    team_out = model_out.properties.ph.team
    assert team_out.project_name == "Existing Passive House"
    assert team_out.year_constructed == 1985
    assert team_out.owner_is_client is True


def test_set_project_data_sets_new_fields_and_propagates_to_phx_metr_and_wufi(fake_igh) -> None:
    """Optional inputs update ProjectTeam, survive HBJSON round-trip, and reach PHX/METr/WUFI (#108)."""
    hb_room = Room.from_box("Zone_1", 5.0, 4.0, 3.0)
    hb_model = Model("Fresh_Model", [hb_room])
    designer = ProjectTeamMember("Ed May", "220 36th St", "Brooklyn", "11232")

    compo = GHCompo_SetProjectData(
        fake_igh,
        None,
        None,
        None,
        designer,
        hb_model,
        "Industry City Retrofit",
        2026,
        True,
    )
    model_out = compo.run()

    assert model_out is not None
    restored = Model.from_dict(model_out.to_dict())
    team = restored.properties.ph.team
    assert team.project_name == "Industry City Retrofit"
    assert team.year_constructed == 2026
    assert team.owner_is_client is True
    assert team.designer.name == "Ed May"

    phx_pd = get_project_data_from_hb_model(restored)
    assert phx_pd.project_name == "Industry City Retrofit"
    assert phx_pd.year_constructed == 2026
    assert phx_pd.owner_is_client is True

    metr_dict = metr_project_data(phx_pd)
    assert metr_dict["pN"] == "Industry City Retrofit"
    assert metr_dict["bYCon"] == "2026"
    assert metr_dict["oIsC"] is True

    wufi_nodes = {node.node_name: node.node_value for node in wufi_project_data(phx_pd) if hasattr(node, "node_value")}
    assert wufi_nodes["Year_Construction"] == 2026
    assert wufi_nodes["OwnerIsClient"] is True


def test_set_project_data_explicit_falsy_overrides_replace_existing_values(fake_igh) -> None:
    """Explicit empty string, 0, and False overwrite existing truthy values cleanly (#108)."""
    hb_model = _make_model_with_team()

    compo = GHCompo_SetProjectData(
        fake_igh,
        None,
        None,
        None,
        None,
        hb_model,
        "   ",
        0,
        False,
    )
    model_out = compo.run()

    assert model_out is not None
    team_out = model_out.properties.ph.team
    assert team_out.project_name is None
    assert team_out.year_constructed == 0
    assert team_out.owner_is_client is False

    phx_pd = get_project_data_from_hb_model(Model.from_dict(model_out.to_dict()))
    metr_dict = metr_project_data(phx_pd)
    assert "pN" not in metr_dict
    assert metr_dict["bYCon"] == "0"
    assert metr_dict["oIsC"] is False


@pytest.mark.parametrize(
    ("raw_name", "expected_name"),
    [
        ("  Passive House 1  ", "Passive House 1"),
        ("", None),
        ("   ", None),
        (1234, "1234"),
    ],
)
def test_set_project_data_coerces_project_name(fake_igh, raw_name, expected_name) -> None:
    """Project name strips surrounding whitespace and normalizes blank strings to None (#108)."""
    hb_model = _make_model_with_team()
    compo = GHCompo_SetProjectData(fake_igh, None, None, None, None, hb_model, raw_name, None, None)
    model_out = compo.run()
    assert model_out is not None
    assert model_out.properties.ph.team.project_name == expected_name


@pytest.mark.parametrize(
    ("raw_year", "expected_year"),
    [
        (2026, 2026),
        ("2026", 2026),
        (" 1920 ", 1920),
        (2026.0, 2026),
        (0, 0),
        ("0", 0),
    ],
)
def test_set_project_data_coerces_year_constructed(fake_igh, raw_year, expected_year: int) -> None:
    """Year constructed accepts ints, integer strings, whole floats, and 0 (#108)."""
    hb_model = _make_model_with_team()
    compo = GHCompo_SetProjectData(fake_igh, None, None, None, None, hb_model, None, raw_year, None)
    model_out = compo.run()
    assert model_out is not None
    assert model_out.properties.ph.team.year_constructed == expected_year
    assert type(model_out.properties.ph.team.year_constructed) is int


@pytest.mark.parametrize(
    ("raw_flag", "expected_flag"),
    [
        (True, True),
        (False, False),
        (1, True),
        (0, False),
        (1.0, True),
        (0.0, False),
        ("true", True),
        ("YES", True),
        ("y", True),
        ("on", True),
        ("1", True),
        ("false", False),
        ("NO", False),
        ("n", False),
        ("off", False),
        ("0", False),
    ],
)
def test_set_project_data_coerces_owner_is_client(fake_igh, raw_flag, expected_flag: bool) -> None:
    """owner_is_client accepts bools, numeric flags, and standard boolean strings (#108)."""
    hb_model = _make_model_with_team()
    compo = GHCompo_SetProjectData(fake_igh, None, None, None, None, hb_model, None, None, raw_flag)
    model_out = compo.run()
    assert model_out is not None
    assert model_out.properties.ph.team.owner_is_client is expected_flag


@pytest.mark.parametrize(
    "bad_year",
    [-1, -1950, 2025.5, True, False, "abc", "", "2025.5", float("nan"), float("inf")],
)
def test_set_project_data_rejects_invalid_year_constructed(fake_igh, bad_year) -> None:
    """Negative, fractional, boolean, and non-numeric years raise ValueError (#108)."""
    hb_model = _make_model_with_team()
    with pytest.raises(ValueError, match="year_constructed"):
        GHCompo_SetProjectData(fake_igh, None, None, None, None, hb_model, None, bad_year, None)


@pytest.mark.parametrize(
    "bad_flag",
    [-1, 2, 0.5, 1.5, "maybe", "", float("nan"), float("inf")],
)
def test_set_project_data_rejects_invalid_owner_is_client(fake_igh, bad_flag) -> None:
    """Unrecognized boolean values raise ValueError (#108)."""
    hb_model = _make_model_with_team()
    with pytest.raises(ValueError, match="owner_is_client"):
        GHCompo_SetProjectData(fake_igh, None, None, None, None, hb_model, None, None, bad_flag)


@pytest.mark.parametrize(
    ("role_name", "arg_index"),
    [
        ("customer", 0),
        ("building", 1),
        ("owner", 2),
        ("designer", 3),
    ],
)
def test_set_project_data_replaces_each_member_role_independently(fake_igh, role_name: str, arg_index: int) -> None:
    """Replacing any single ProjectTeamMember role updates only that role, isolates it, and round-trips (#108)."""
    hb_model = _make_model_with_team()
    expected_existing = {
        "customer": "Alice Client",
        "building": "Site A",
        "owner": "Bob Owner",
        "designer": "Carol Architect",
    }
    replacement = ProjectTeamMember("Replaced " + role_name, "99 Test Way", "Brooklyn", "11201")
    role_args = [None, None, None, None]
    role_args[arg_index] = replacement

    compo = GHCompo_SetProjectData(fake_igh, role_args[0], role_args[1], role_args[2], role_args[3], hb_model)
    model_out = compo.run()
    assert model_out is not None

    team_out = model_out.properties.ph.team
    assert getattr(team_out, role_name).name == "Replaced " + role_name
    assert getattr(team_out, role_name) is not replacement
    for other_role, other_name in expected_existing.items():
        if other_role != role_name:
            assert getattr(team_out, other_role).name == other_name

    restored_team = Model.from_dict(model_out.to_dict()).properties.ph.team
    assert getattr(restored_team, role_name).name == "Replaced " + role_name
    for other_role, other_name in expected_existing.items():
        if other_role != role_name:
            assert getattr(restored_team, other_role).name == other_name


def test_set_project_data_does_not_mutate_input_model_or_members(fake_igh) -> None:
    """Output model team and members are isolated copies of inputs (#108)."""
    hb_model = _make_model_with_team()
    supplied_owner = ProjectTeamMember("New Owner", "10 Park Ave", "NYC", "10016")

    compo = GHCompo_SetProjectData(
        fake_igh,
        None,
        None,
        supplied_owner,
        None,
        hb_model,
        "Updated Project",
        2030,
        False,
    )
    model_out = compo.run()
    assert model_out is not None
    assert model_out.properties.ph.team.owner.name == "New Owner"
    assert model_out.properties.ph.team.owner is not supplied_owner

    # Original model is untouched
    assert hb_model.properties.ph.team.project_name == "Existing Passive House"
    assert hb_model.properties.ph.team.year_constructed == 1985
    assert hb_model.properties.ph.team.owner_is_client is True
    assert hb_model.properties.ph.team.owner.name == "Bob Owner"

    # Mutating output members does not mutate supplied inputs or original model
    model_out.properties.ph.team.owner.name = "Mutated Owner"
    model_out.properties.ph.team.customer.name = "Mutated Customer"
    assert supplied_owner.name == "New Owner"
    assert hb_model.properties.ph.team.customer.name == "Alice Client"


def test_set_project_data_preserves_future_upstream_team_attributes_via_duplicate(fake_igh, monkeypatch) -> None:
    """Starting from existing_team.duplicate() preserves future upstream ProjectTeam fields (#108)."""
    orig_dup = ProjectTeam.duplicate

    def _patched_dup(self):
        dup = orig_dup(self)
        dup.future_team_field = getattr(self, "future_team_field", None)
        return dup

    monkeypatch.setattr(ProjectTeam, "duplicate", _patched_dup)

    hb_model = _make_model_with_team()
    hb_model.properties.ph.team.future_team_field = "upstream-value"

    compo = GHCompo_SetProjectData(fake_igh, None, None, None, None, hb_model)
    model_out = compo.run()
    assert model_out is not None
    assert model_out.properties.ph.team.future_team_field == "upstream-value"
