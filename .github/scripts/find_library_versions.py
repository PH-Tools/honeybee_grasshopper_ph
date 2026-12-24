#!/usr/bin/env python3
"""Print the latest PyPI version of each PH-Tools library, as workflow outputs.

    python3 find_library_versions.py >> "$GITHUB_OUTPUT"

The installer pins these versions exactly, so an old one would stay with the users of this release. PyPI can
report the previous version for some minutes after an upload. Each library is tagged on GitHub before it is
uploaded, so this stops if PyPI is behind the tag. Standard library and git only.
"""

import json
import sys
import urllib.request

from find_sibling_releases import latest_tag

# -- The name of each library on GitHub (also the name of the workflow output) and on PyPI.
LIBRARIES = {
    "honeybee_ph": "honeybee-ph",
    "PHX": "PHX",
    "PH_units": "PH-units",
    "honeybee_ref": "honeybee-ref",
}


def pypi_version(name: str) -> str:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=30) as response:
        return json.load(response)["info"]["version"]


def main() -> None:
    versions = {repo: pypi_version(name) for repo, name in LIBRARIES.items()}
    for repo, version in versions.items():
        tag = latest_tag(f"https://github.com/PH-Tools/{repo}.git")
        if tag != f"v{version}":
            sys.exit(
                f"::error::PyPI has {LIBRARIES[repo]} {version}, but the latest tag of {repo} is {tag}. Nothing was "
                f"pushed or published. If the CI run of {repo} has just completed, wait a few minutes for PyPI, then "
                "start a new run. If its upload failed, publish that library first: its latest tag must be on PyPI."
            )
    for repo, version in versions.items():
        print(f"{repo}={version}")


if __name__ == "__main__":
    main()
