#!/usr/bin/env python3
"""Print the release tags of the two repos that the installer downloads from GitHub, as workflow outputs.

    python3 find_sibling_releases.py >> "$GITHUB_OUTPUT"

The installer gives users the latest Honeybee-PH+ release, not its 'main'. So this stops the release if 'main'
of Honeybee-PH+ has components that are not in a release, unless ALLOW_UNRELEASED_PLUS is 'true'.
Standard library and git only.
"""

import os
import re
import subprocess
import sys
import tempfile

PLUS_URL = "https://github.com/PH-Tools/honeybee_grasshopper_ph_plus.git"
IO_URL = "https://github.com/PH-Tools/PH_GH_Component_IO.git"
# -- What a user gets from Honeybee-PH+: the user objects and the package behind them.
PLUS_COMPONENTS = ("honeybee_grasshopper_ph_plus/user_objects", "honeybee_ph_plus_rhino")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE, text=True).stdout


def latest_tag(url: str) -> str:
    """Return the release tag with the highest version."""
    tags = re.findall(r"refs/tags/(v\d+\.\d+\.\d+)$", _git("ls-remote", "--tags", "--refs", url), re.MULTILINE)
    if not tags:
        sys.exit(f"::error::{url} has no release tag such as v1.2.3, so the installer has nothing to download.")
    return max(tags, key=lambda tag: [int(number) for number in tag[1:].split(".")])


def unreleased_files(url: str, tag: str, folders: "tuple[str, ...]") -> "list[str]":
    """Return the files in these folders that differ between the tag and 'main', Markdown notes left out."""
    with tempfile.TemporaryDirectory() as clone:
        _git("clone", "--quiet", "--bare", "--filter=blob:none", url, clone)
        paths = (*folders, ":(exclude,glob)**/*.md")
        return _git("-C", clone, "diff", "--name-only", "--no-renames", tag, "main", "--", *paths).splitlines()


def main() -> None:
    plus_tag = latest_tag(PLUS_URL)
    files = unreleased_files(PLUS_URL, plus_tag, PLUS_COMPONENTS)
    if files:
        message = f"Honeybee-PH+ has {len(files)} changed file(s) on main that are not in {plus_tag}, ie: {files[0]}."
        if os.environ.get("ALLOW_UNRELEASED_PLUS") != "true":
            sys.exit(
                f"::error::{message} Nothing was pushed or published. Release Honeybee-PH+ first, then start a new "
                f"run. To release with the components of {plus_tag}, tick 'Release even if Honeybee-PH+ has "
                "components on main that are not in a release'."
            )
        print(f"::warning::{message} This release installs {plus_tag}.", file=sys.stderr)
    io_tag = latest_tag(IO_URL)
    print(f"hbph_plus_tag={plus_tag}\nph_gh_io_tag={io_tag}")


if __name__ == "__main__":
    main()
