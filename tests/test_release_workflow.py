# -*- coding: utf-8 -*-
"""The release job publishes only what it tested, and only its push step can read the deploy key."""

import re
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "release.yml"


def _steps() -> list:
    """Return the text of each step, without comments. Text, because PyYAML is not a requirement of this repo."""
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    text = "\n".join(line for line in lines if not line.lstrip().startswith("#"))
    return re.split(r"^      - ", text, flags=re.MULTILINE)


def test_only_the_push_step_has_the_deploy_key_and_it_runs_no_python():
    """The key can push to 'main' past the required checks. Tests and packages must not be able to read it (#156)."""
    with_key = [step for step in _steps() if "RELEASE_DEPLOY_KEY" in step]
    assert [step.splitlines()[0] for step in with_key] == ["name: Push the release"]
    runs = re.findall(r"\b(?:python3?|pytest|pip|uv|bump-my-version|uses:)(?=\s)", with_key[0])
    assert not runs, "Move {} to a step before 'Push the release', which has the deploy key.".format(runs)


def test_the_tested_commit_is_the_one_that_is_pushed():
    """A rebase after the tests published changes that they never saw (#154)."""
    text = "\n".join(_steps())
    assert not re.search(
        r"git (pull|rebase|merge)\b|--force|push -f", text
    ), "Do not take in changes from 'main' after the tests. If 'main' moved, stop and ask for a new run."
    assert text.count("push --atomic") == len(re.findall(r"\bgit\b.*\bpush\b", text)) == 1
