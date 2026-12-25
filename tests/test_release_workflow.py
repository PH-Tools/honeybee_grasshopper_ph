# -*- coding: utf-8 -*-
"""The release job publishes only what it tested, and only its push step can read the deploy key."""

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PUSH_SCRIPT = ROOT / ".github" / "scripts" / "push_release.sh"


def _steps() -> list:
    """Return the text before the first step, then each step, without comments. PyYAML is not a requirement here."""
    lines = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8").splitlines()
    text = "\n".join(line for line in lines if not line.lstrip().startswith("#"))
    return re.split(r"^      - ", text, flags=re.MULTILINE)


def test_only_the_push_script_has_the_deploy_key():
    """The key can push to 'main' past the required checks. Tests and packages must not be able to read it (#156)."""
    with_key = [step for step in _steps() if "RELEASE_DEPLOY_KEY" in step]
    assert [step.splitlines()[0] for step in with_key] == [
        "name: Push the release"
    ], "Only the step 'Push the release' may have the deploy key."
    assert with_key[0].split("run: ")[1].strip() == "bash .github/scripts/push_release.sh"


def test_the_installer_is_tested_in_the_commit_that_is_tagged():
    """A rebase after the tests published changes that they never saw (#154)."""
    steps = _steps()
    names = [step.splitlines()[0] for step in steps]
    commit = names.index("name: Commit and tag")
    assert names[commit + 1] == "name: Push the release", "Nothing may change the tested commit before the push."
    commands = [line.split()[:2] for line in steps[commit].split("run: |\n")[1].splitlines() if line.strip()]
    assert commands == [["git", "add"], ["git", "commit"], ["PYTHONDONTWRITEBYTECODE=1", "python"], ["git", "tag"]]
    assert "pytest -p no:cacheprovider tests/test_installer.py" in steps[commit]


def _git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def job(tmp_path, monkeypatch):
    """A clone with a tagged release commit, as the job has it before the push. 'remote.git' stands in for GitHub."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv("GIT_{}_NAME".format(role), "Test")
        monkeypatch.setenv("GIT_{}_EMAIL".format(role), "test@example.com")
    remote, clone = tmp_path / "remote.git", tmp_path / "job"
    _git(tmp_path, "init", "--quiet", "--bare", str(remote))
    _git(tmp_path, "clone", "--quiet", str(remote), str(clone))
    _git(clone, "config", "url.{}.insteadOf".format(remote), "git@github.com:PH-Tools/test.git")
    _git(clone, "commit", "--quiet", "--allow-empty", "-m", "first")
    _git(clone, "commit", "--quiet", "--allow-empty", "-m", "tested")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "commit", "--quiet", "--allow-empty", "-m", "release")
    _git(clone, "tag", "v9.8.7")
    return clone


def _push(job: Path) -> "tuple[int, str, list]":
    """Run the script. Return its exit code, its output, and the commits and tags on the remote."""
    env = dict(
        os.environ,
        TAG="v9.8.7",
        RELEASE_DEPLOY_KEY="key",
        RUNNER_TEMP=str(job.parent),
        GITHUB_SERVER_URL="https://github.com",
        GITHUB_REPOSITORY="PH-Tools/test",
    )
    result = subprocess.run(["bash", str(PUSH_SCRIPT)], cwd=job, env=env, capture_output=True, text=True)
    assert not (job.parent / "release_deploy_key").exists()
    remote = job.parent / "remote.git"
    published = _git(remote, "log", "--format=%s", "main").split() + _git(remote, "tag").split()
    return result.returncode, result.stdout, published


def _add_hook(path: Path, script: str) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text("#!/bin/sh\n" + script)
    path.chmod(0o755)


def test_the_push_publishes_the_commit_and_the_tag_and_runs_no_hook(job):
    _add_hook(job / ".git" / "hooks" / "pre-push", "exit 1\n")
    code, _, published = _push(job)
    assert (code, published) == (0, ["release", "tested", "first", "v9.8.7"])


def test_the_release_stops_if_main_moved(job):
    _git(
        job,
        "push",
        "--quiet",
        "origin",
        "{}:main".format(_git(job, "commit-tree", "HEAD^{tree}", "-p", "HEAD~1", "-m", "merged")),
    )
    code, output, published = _push(job)
    assert (code, published) == (1, ["merged", "tested", "first"])
    assert "::error::main moved" in output


def test_the_release_stops_if_main_went_back(job):
    """The release commit is still ahead of an older 'main', so a plain push would bring back what was removed."""
    _git(job, "push", "--quiet", "--force", "origin", "HEAD~2:main")
    code, output, published = _push(job)
    assert (code, published) == (1, ["first"])
    assert "::error::main moved" in output


def test_a_refused_push_names_the_key_and_the_ruleset(job):
    _add_hook(job.parent / "remote.git" / "hooks" / "pre-receive", "exit 1\n")
    code, output, published = _push(job)
    assert (code, published) == (1, ["tested", "first"])
    assert "main has not moved" in output


def test_the_release_goes_on_if_the_connection_broke_after_the_push(job):
    """git reports an error, but GitHub has the commit and the tag. Here an earlier push put them there."""
    assert _push(job)[0] == 0
    _git(job, "config", "--remove-section", "url.{}".format(job.parent / "remote.git"))
    _git(job, "config", "url.{}.insteadOf".format(job.parent / "no_such_remote"), "git@github.com:PH-Tools/test.git")
    code, output, published = _push(job)
    assert (code, published) == (0, ["release", "tested", "first", "v9.8.7"])
    assert "The release goes on" in output
