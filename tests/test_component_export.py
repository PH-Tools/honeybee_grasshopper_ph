# -*- coding: utf-8 -*-
"""The exported components: each '.ghuser' file, and the copy of its script in 'src/' (#167)."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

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


def test_the_export_util_is_not_released():
    """Users cannot use it, and the released copy was older than the maintainer's, with the same name."""
    found = sorted(path.name for path in FOLDER.glob("*/*Util_Update_GHCompos*"))
    assert not found, (
        "{} must not be released. Delete it from user_objects and src, and from the 'honeybee_grasshopper_ph' folder "
        "in the Grasshopper UserObjects folder of your Rhino. Keep only the util at the top level of "
        "UserObjects.".format(found)
    )
