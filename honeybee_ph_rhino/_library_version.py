# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""Refuse a honeybee-ph library that these components cannot work with.

The components are copied from GitHub and honeybee-ph is installed by pip, so one can be updated
without the other.
"""

# -- The honeybee-ph format these components build ('honeybee_ph_utils.format_version').
SUPPORTED_FORMAT_VERSION = 2


def installed_format_version():
    # type: () -> int
    """Return the format version of the installed honeybee-ph. Releases before 2.0 have none: 1."""
    import honeybee_ph_utils  # noqa: F401 -- a missing honeybee-ph is its own error, not an old one

    try:
        from honeybee_ph_utils.format_version import FORMAT_VERSION
    except ImportError:
        return 1
    return FORMAT_VERSION


def check_honeybee_ph_version():
    # type: () -> None
    """Raise ImportError if the installed honeybee-ph is older or newer than these components need."""
    found = installed_format_version()
    if found != SUPPORTED_FORMAT_VERSION:
        raise ImportError(
            "These Honeybee-PH components need the honeybee-ph {}.x library, but the one installed is {}.\n"
            "Download and run the latest hbph_installer.ghx from "
            "https://github.com/PH-Tools/honeybee_grasshopper_ph/releases/latest and restart Rhino.".format(
                SUPPORTED_FORMAT_VERSION, "older" if found < SUPPORTED_FORMAT_VERSION else "newer"
            )
        )
