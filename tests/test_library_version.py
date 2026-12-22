# -*- coding: utf-8 -*-
"""The components refuse a honeybee-ph library of another major version, with the remedy."""

import sys

import pytest

from honeybee_ph_rhino import _library_version


def test_matching_library_is_accepted():
    assert _library_version.installed_format_version() == _library_version.SUPPORTED_FORMAT_VERSION
    _library_version.check_honeybee_ph_version()


def test_honeybee_ph_1_is_refused(monkeypatch):
    """honeybee-ph 1.x has no 'honeybee_ph_utils.format_version' module."""
    monkeypatch.setitem(sys.modules, "honeybee_ph_utils.format_version", None)
    with pytest.raises(ImportError, match="need the honeybee-ph 2.x library.*older") as error:
        _library_version.check_honeybee_ph_version()
    assert "hbph_installer.ghx" in str(error.value)


def test_a_newer_library_is_refused(monkeypatch):
    monkeypatch.setattr("honeybee_ph_utils.format_version.FORMAT_VERSION", 3)
    with pytest.raises(ImportError, match="newer"):
        _library_version.check_honeybee_ph_version()
