# -*- coding: utf-8 -*-
"""Write WUFI XML Settings: shading between Building Segments is off unless asked, and reaches both writers.

https://github.com/PH-Tools/PHX/issues/312
"""

from __future__ import annotations

import PHX.run
import pytest

from honeybee_ph_rhino.gh_compo_io.write_metr_json import GHCompo_WriteMetrJson
from honeybee_ph_rhino.gh_compo_io.write_wufi_xml_settings import GHCompo_WriteWufiXmlSettings
from honeybee_ph_rhino.gh_compo_io.write_wuif_xml import GHCompo_WriteWufiXml


@pytest.mark.parametrize(
    "inputs, expected",
    [
        ({}, False),  # -- A component saved before the input existed
        ({"_shade_between_segments": None}, False),
        ({"_shade_between_segments": False}, False),
        ({"_shade_between_segments": True}, True),
    ],
)
@pytest.mark.parametrize("writer", [GHCompo_WriteWufiXml, GHCompo_WriteMetrJson])
def test_shading_between_segments_reaches_the_converter(fake_igh, monkeypatch, inputs, expected, writer):
    commands = []
    monkeypatch.setattr(PHX.run, "_run_subprocess", lambda c: commands.append(c) or ("", ""))
    monkeypatch.setattr(PHX.run.os.path, "isfile", lambda _: True)
    settings = GHCompo_WriteWufiXmlSettings(fake_igh, None, None, None, None, None, **inputs).run()

    writer(fake_igh, "out", "/tmp", "model.hbjson", settings, True).run()

    ((*_, log_level, shade_between_segments),) = commands
    assert (log_level, shade_between_segments) == ("0", str(expected))
