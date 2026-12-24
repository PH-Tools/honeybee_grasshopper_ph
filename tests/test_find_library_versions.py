from pathlib import Path

import pytest


@pytest.fixture
def find(monkeypatch):
    """The script, with every library at 1.10.0 on PyPI and on GitHub."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parent.parent / ".github" / "scripts"))
    import find_library_versions

    monkeypatch.setattr(find_library_versions, "pypi_version", lambda name: "1.10.0")
    monkeypatch.setattr(find_library_versions, "latest_tag", lambda url: "v1.10.0")
    return find_library_versions


def test_the_versions_are_the_workflow_outputs(find, capsys):
    find.main()
    assert capsys.readouterr().out == "honeybee_ph=1.10.0\nPHX=1.10.0\nPH_units=1.10.0\nhoneybee_ref=1.10.0\n"


def test_a_version_that_pypi_does_not_show_yet_stops_the_release(find, monkeypatch, capsys):
    monkeypatch.setattr(find, "latest_tag", lambda url: "v1.11.0" if url.endswith("/PHX.git") else "v1.10.0")
    with pytest.raises(SystemExit, match="PyPI has PHX 1.10.0, but the latest tag of PHX is v1.11.0"):
        find.main()
    assert capsys.readouterr().out == ""
