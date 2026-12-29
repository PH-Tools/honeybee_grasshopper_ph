# -*- coding: utf-8 -*-
"""The exported components: each '.ghuser' file, and the copy of its script in 'src/' (#167)."""

from __future__ import annotations

import re
import struct
import zlib
from pathlib import Path

from honeybee_ph_rhino import gh_compo_io
from honeybee_ph_rhino.gh_compo_io.shw._pipe_diameter import LISTED_SIZES, MM_PER_INCH

FOLDER = Path(__file__).resolve().parent.parent / "honeybee_grasshopper_ph"
GH_STRING = 10  # The type code of a string in a Grasshopper archive


def _item(archive: bytes, name: str) -> tuple[int, int] | None:
    """Return the type code of a named item in a Grasshopper archive, and where its value starts."""
    # -- An item is: length of the name, name, index (-1 when there is only one), type code, value
    key = bytes([len(name)]) + name.encode("ascii") + struct.pack("<i", -1)
    start = archive.find(key)
    if start < 0:
        return None
    start += len(key)
    return struct.unpack_from("<i", archive, start)[0], start + 4


def _component(user_object: bytes) -> bytes:
    """Return the archive of the component inside a '.ghuser' file. Both are raw deflate data."""
    outer = zlib.decompress(user_object, -15)
    item = _item(outer, "Object")
    assert item, "Not a Grasshopper user object"
    size = struct.unpack_from("<i", outer, item[1])[0]
    return zlib.decompress(outer[item[1] + 4 : item[1] + 4 + size], -15)


def _script(user_object: bytes) -> str | None:
    """Return the Python script of a '.ghuser' file, or None for a value list, which has no script."""
    component = _component(user_object)
    item = _item(component, "CodeInput")
    if item is None:
        assert b"\x08ListItem" in component, "Neither a GHPython component nor a value list: teach this test to read it"
        return None
    type_code, start = item
    assert type_code == GH_STRING
    # -- .NET writes the length of a string 7 bits at a time, lowest first. The high bit means 'more to come'.
    size = shift = 0
    while True:
        byte = component[start]
        start += 1
        size |= (byte & 0x7F) << shift
        shift += 7
        if byte < 0x80:
            return _lf(component[start : start + size].decode("utf-8"))


def _lf(text: str) -> str:
    """Git stores 'src/' with LF, while a component can hold CRLF."""
    return text.replace("\r\n", "\n")


def test_each_src_file_is_the_script_of_its_component():
    """An old export util removed every '\\n' escape from 'src/', and nothing noticed."""
    scripts = {path.stem: _script(path.read_bytes()) for path in FOLDER.glob("user_objects/*.ghuser")}
    scripts = {name: script for name, script in scripts.items() if script is not None}
    src = {path.stem: _lf(path.read_bytes().decode("utf-8")) for path in FOLDER.glob("src/*.py")}
    assert scripts, "Found no components"
    wrong = sorted(name for name in scripts.keys() | src.keys() if scripts.get(name) != src.get(name))
    assert not wrong, (
        "The script in src/ is not the one in user_objects/ for {}. Do not edit src/. Run the export util in "
        "Grasshopper and commit both folders. See '.ghuser files and the export step' in "
        "context/ARCHITECTURE.md.".format(wrong)
    )


def test_each_component_calls_a_class_that_exists():
    """A component stayed in the release for more than a year after its class was removed (#146)."""
    scripts = {path.stem: path.read_text(encoding="utf-8") for path in FOLDER.glob("src/*.py")}
    assert scripts, "Found no components"
    calls = {name: re.findall(r"\bgh_compo_io\.(GHCompo_\w+)", script) for name, script in scripts.items()}
    unread = sorted(name for name in calls if not calls[name])
    assert not unread, "No 'gh_compo_io.GHCompo_...' call in {}: teach this test to read it".format(unread)
    missing = sorted((name, call) for name in calls for call in calls[name] if not hasattr(gh_compo_io, call))
    assert not missing, (
        "gh_compo_io does not export the class that these components call: {}. Export the class in "
        "gh_compo_io/__init__.py. If the component is retired, delete it from user_objects and src, and from the "
        "'honeybee_grasshopper_ph' folder in the Grasshopper UserObjects folder of your Rhino, or the next export "
        "adds it again.".format(missing)
    )


def test_no_component_is_released_with_dev_on():
    """With DEV on, a component imports its class from a module path that can change, not from gh_compo_io (#146)."""
    scripts = {path.stem: path.read_text(encoding="utf-8") for path in FOLDER.glob("src/*.py")}
    assert scripts, "Found no components"
    # -- Some scripts set DEV twice: the last assignment counts
    dev = {name: re.findall(r"^\s*DEV\s*=\s*(.*)", script, re.MULTILINE)[-1:] for name, script in scripts.items()}
    off = re.compile(r".*set_component_params\(ghenv,\s*dev\s*=\s*False\s*\)")
    wrong = sorted(name for name in dev if not (dev[name] and off.match(dev[name][0])))
    assert not wrong, (
        "These components must end with DEV = ...set_component_params(ghenv, dev=False): {}. Set it in Grasshopper, save the "
        "component over its installed .ghuser, and run the export util.".format(wrong)
    )


def test_the_pipe_diameter_list_gives_the_listed_sizes():
    """The list once gave WUFI's size numbers, which the SHW pipe components read as millimeters (#166)."""
    archive = _component((FOLDER / "user_objects" / "HBPH - SHW Pipe Diameter.ghuser").read_bytes())

    def strings(name: bytes) -> list[str]:
        key = bytes([len(name)]) + name + struct.pack("<ii", -1, GH_STRING)
        return [part[1 : 1 + part[0]].decode("utf-8") for part in archive.split(key)[1:]]

    items = list(zip(strings(b"Name")[1:], strings(b"Expression")))  # -- The first name is the component's
    expected = [(label.replace(" in", '"'), '"{:g} mm"'.format(inches * MM_PER_INCH)) for label, inches in LISTED_SIZES]
    assert items == expected, (
        "The 'HBPH - SHW Pipe Diameter' list must give the sizes in shw/_pipe_diameter.py, with their units. Correct "
        "the list in Grasshopper, save it over its installed .ghuser, and run the export util."
    )


def test_the_export_util_is_not_released():
    """Users cannot use it, and the released copy was older than the maintainer's, with the same name."""
    found = sorted(path.name for path in FOLDER.glob("*/*Util_Update_GHCompos*"))
    assert not found, (
        "{} must not be released. Delete it from user_objects and src, and from the 'honeybee_grasshopper_ph' folder "
        "in the Grasshopper UserObjects folder of your Rhino. Keep only the util at the top level of "
        "UserObjects.".format(found)
    )
