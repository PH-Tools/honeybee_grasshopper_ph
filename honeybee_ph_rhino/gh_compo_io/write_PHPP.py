# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""GHCompo Interface: HBPH - Write to PHPP."""

import os

try:
    from typing import Optional
except ImportError:
    pass  # IronPython 2.7

try:
    import honeybee.config
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from honeybee_ph_rhino import gh_io
except ImportError as e:
    raise ImportError("\nFailed to import honeybee_ph_rhino:\n\t{}".format(e))

try:
    from PHX import run
except ImportError as e:
    raise ImportError("\nFailed to import PHX:\n\t{}".format(e))


class GHCompo_WriteToPHPP(object):
    # -- PHX starts this warning with this name, in every version.
    VERSION_WARNING = "PHPPVersionWarning:"
    VERSION_ADVICE = (
        "Warning: It appears that the PHPP Version and the PHI "
        "Certification Version do not match? If you are writing to a "
        "PHPP v10, be sure to add a 'HBPH PHI-Certification' component to the "
        "'Building Segment', and set the '_phpp_version' to '10'."
    )

    def __init__(self, _IGH, _hb_json_file, _activate_variants, _write, _clear_stale=False):
        # type: (gh_io.IGH, str, str, bool, Optional[bool]) -> None
        self.IGH = _IGH
        self.hb_json_file = _hb_json_file
        self.activate_variants = _activate_variants or "False"
        # -- Off unless explicitly set True: clearing removes rows a user may have entered.
        self.clear_stale = "True" if str(_clear_stale).strip().lower() == "true" else "False"
        self.write = _write or False

    def os_name(self, _os_name):
        # type: (str) -> str
        """Return the OS name as a nice string."""
        if _os_name == "nt":
            return "Windows"
        elif _os_name == "posix":
            return "Mac/Linux"
        else:
            return _os_name

    def run(self):
        # type: () -> None
        if not (self.write and self.hb_json_file):
            self.IGH.warning("Please open a valid PHPP file in Excel, and set '_write' to True.")
            return None

        try:
            stdout, _ = run.write_hbjson_to_phpp(
                self.hb_json_file,
                honeybee.config.folders.python_package_path,
                self.activate_variants,
                self.clear_stale,
            )
        except getattr(run, "PHPPExportError", ()) as e:  # -- An older PHX does not have it
            self.show_messages(e.stdout)
            self.IGH.error(str(e))
            return None

        self.show_messages(stdout)
        return None

    def show_messages(self, _stdout):
        # type: (str) -> None
        """Show each different remark and warning of the export once, with a count if it repeats."""
        read_phpp_messages = getattr(run, "read_phpp_messages", None)
        if read_phpp_messages is None:
            # -- An older PHX does not mark its messages.
            if any(self.VERSION_WARNING in line for line in _stdout.split("\n")):
                self.IGH.warning(self.VERSION_ADVICE)
            return None

        # -- An 'error' message is also the text of the PHPPExportError.
        messages = [message for message in read_phpp_messages(_stdout) if message[0] != "error"]
        for i, message in enumerate(messages):
            if message in messages[:i]:
                continue
            level, text = message
            count = messages.count(message)
            if count > 1:
                text = "{} (x{})".format(text, count)
            if self.VERSION_WARNING in text:
                text = "{}\n{}".format(text, self.VERSION_ADVICE)
            show = self.IGH.remark if level == "remark" else self.IGH.warning
            show(text)
        return None
