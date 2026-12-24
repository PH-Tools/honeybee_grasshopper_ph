# -*- coding: utf-8 -*-
"""Write to PHPP: the warnings, refusals and failures of the export show on the component.

https://github.com/PH-Tools/PHX/issues/62
"""

from __future__ import annotations

import PHX.run
import pytest

from honeybee_ph_rhino.gh_compo_io.write_PHPP import GHCompo_WriteToPHPP

VERSION_WARNING = "warning|PHPPVersionWarning: the HBJSON PHI Certification version (V=9) does not match (V=10)."


class PHPPExportError(Exception):
    """As in 'PHX.run'."""

    stdout = "warning|Too long.\nerror|61 Assemblies, room for 60.\n"


def _read_messages(stdout: str) -> list[tuple[str, str]]:
    """A short form of the marked lines that 'PHX.run.read_phpp_messages' reads."""
    return [tuple(line.split("|")) for line in stdout.splitlines()]


def _balloons(fake_igh, monkeypatch, write, *, is_new_phx=True) -> list[tuple[str, str]]:
    shown: list[tuple[str, str]] = []
    for level in ("remark", "warning", "error"):
        monkeypatch.setattr(fake_igh, level, lambda text, level=level: shown.append((level, text)), raising=False)
    monkeypatch.setattr(PHX.run, "write_hbjson_to_phpp", write)
    monkeypatch.setattr(PHX.run, "read_phpp_messages", _read_messages, raising=False)
    monkeypatch.setattr(PHX.run, "PHPPExportError", PHPPExportError, raising=False)
    if not is_new_phx:
        monkeypatch.delattr(PHX.run, "read_phpp_messages")
        monkeypatch.delattr(PHX.run, "PHPPExportError")
    GHCompo_WriteToPHPP(fake_igh, "model.hbjson", None, True).run()
    return shown


def test_each_different_message_shows_once_at_its_own_level(fake_igh, monkeypatch) -> None:
    stdout = "remark|A copy is here.\nwarning|Too long.\nwarning|No people.\nwarning|Too long.\n"

    shown = _balloons(fake_igh, monkeypatch, lambda *_: (stdout, ""))

    assert shown == [("remark", "A copy is here."), ("warning", "Too long. (x2)"), ("warning", "No people.")]


@pytest.mark.parametrize("is_new_phx", [True, False], ids=["new-PHX", "older-PHX"])
def test_the_version_warning_still_says_what_to_do(fake_igh, monkeypatch, is_new_phx: bool) -> None:
    [(level, text)] = _balloons(fake_igh, monkeypatch, lambda *_: (VERSION_WARNING, ""), is_new_phx=is_new_phx)

    assert level == "warning"
    assert "set the '_phpp_version' to '10'" in text


def test_a_refusal_is_an_error_with_the_warnings_before_it(fake_igh, monkeypatch) -> None:
    def _refuse(*_):
        raise PHPPExportError("61 Assemblies, room for 60.")

    shown = _balloons(fake_igh, monkeypatch, _refuse)

    assert shown == [("warning", "Too long."), ("error", "61 Assemblies, room for 60.")]


@pytest.mark.parametrize("is_new_phx", [True, False], ids=["new-PHX", "older-PHX"])
def test_any_other_exception_is_raised_as_before(fake_igh, monkeypatch, is_new_phx: bool) -> None:
    def _fail(*_):
        raise OSError("No HBJSON file found")

    with pytest.raises(OSError, match="No HBJSON file"):
        _balloons(fake_igh, monkeypatch, _fail, is_new_phx=is_new_phx)


@pytest.mark.skipif(not hasattr(PHX.run, "read_phpp_messages"), reason="the installed PHX does not mark its messages")
def test_the_real_phx_reader_gives_what_the_component_expects(fake_igh, monkeypatch) -> None:
    read_phpp_messages = PHX.run.read_phpp_messages
    monkeypatch.setitem(globals(), "_read_messages", read_phpp_messages)
    stdout = 'Reading: A1\nPHX-MESSAGE {"level": "remark", "text": "A copy."}\nPHX-MESSAGE {"level": "warning", "text": "Long."}'

    assert _balloons(fake_igh, monkeypatch, lambda *_: (stdout, "")) == [("remark", "A copy."), ("warning", "Long.")]
