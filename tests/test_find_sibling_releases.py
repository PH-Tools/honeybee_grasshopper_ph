import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "find_sibling_releases", ROOT / ".github" / "scripts" / "find_sibling_releases.py"
)
find = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(find)


def _commit(repo: Path, file_name: str, *tags: str) -> None:
    path = repo / file_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(file_name)
    author = ("-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false")
    subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
    subprocess.run(["git", "-C", repo, *author, "commit", "-qm", file_name], check=True)
    for tag in tags:
        subprocess.run(["git", "-C", repo, "tag", "--no-sign", tag], check=True)


@pytest.fixture
def repo(tmp_path) -> Path:
    subprocess.run(["git", "init", "-q", "-b", "main", tmp_path], check=True)
    _commit(tmp_path, "honeybee_ph_plus_rhino/first.py", "v1.10.0", "v1.9.0", "v2.0.0-rc1", "nightly")
    return tmp_path


def test_the_highest_version_is_the_latest_release(repo):
    assert find.latest_tag(str(repo)) == "v1.10.0"


def test_a_repo_without_a_release_stops_the_run(tmp_path):
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    with pytest.raises(SystemExit, match="no release tag"):
        find.latest_tag(str(tmp_path))


def test_only_changed_components_count_as_unreleased(repo):
    _commit(repo, "context/notes.txt")
    _commit(repo, "honeybee_ph_plus_rhino/phpp/.index.md")
    assert find.unreleased_files(str(repo), "v1.10.0", find.PLUS_COMPONENTS) == []
    _commit(repo, "honeybee_grasshopper_ph_plus/user_objects/new.ghuser")
    assert find.unreleased_files(str(repo), "v1.10.0", find.PLUS_COMPONENTS) == [
        "honeybee_grasshopper_ph_plus/user_objects/new.ghuser"
    ]


def test_unreleased_components_stop_the_release_unless_allowed(repo, monkeypatch, capsys):
    monkeypatch.setattr(find, "PLUS_URL", str(repo))
    monkeypatch.setattr(find, "IO_URL", str(repo))
    outputs = "hbph_plus_tag=v1.10.0\nph_gh_io_tag=v1.10.0\n"
    monkeypatch.setenv("ALLOW_UNRELEASED_PLUS", "false")
    find.main()
    assert capsys.readouterr() == (outputs, "")

    _commit(repo, "honeybee_ph_plus_rhino/second.py")
    with pytest.raises(SystemExit, match="Release Honeybee-PH\\+ first"):
        find.main()
    assert capsys.readouterr().out == ""

    monkeypatch.setenv("ALLOW_UNRELEASED_PLUS", "true")
    find.main()
    captured = capsys.readouterr()
    assert captured.out == outputs
    assert "::warning::" in captured.err
