# -*- coding: utf-8 -*-
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "update_requirements.py"


def _update(path: Path, *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--requirements-path", str(path), *flags], capture_output=True, text=True
    )


def test_the_new_version_keeps_the_extras_and_the_upper_limit(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("honeybee-core>=1.0\nPHX[all]>=2.0.0,<3\n")
    assert _update(requirements, "--phx=2.1.0").returncode == 0
    assert requirements.read_text() == "honeybee-core>=1.0\nPHX[all]>=2.1.0,<3\n"


@pytest.mark.parametrize("line", ["", "PH-units\n"], ids=["no line", "no version"])
def test_a_package_without_a_line_to_update_stops_the_release(tmp_path, line):
    """The version was dropped without a message (#157)."""
    requirements = tmp_path / "requirements.txt"
    content = "PHX[all]>=2.0.0,<3\n" + line
    requirements.write_text(content)
    result = _update(requirements, "--phx=2.1.0", "--ph-units=1.5.0")
    assert result.returncode == 1
    assert "for: PH-units." in result.stdout
    assert requirements.read_text() == content
