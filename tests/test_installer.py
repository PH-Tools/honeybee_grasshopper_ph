# -*- coding: utf-8 -*-
"""The installer downloads releases from GitHub, never a branch."""

import html
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from ladybug import futil

from honeybee_ph_rhino._component_info_ import RELEASE_VERSION

ROOT = Path(__file__).resolve().parent.parent
INSTALLER = ROOT / "hbph_installer.ghx"
INSTALLER_V1 = ROOT / "hbph_installer_v1.ghx"
TAG_LINE = re.compile(r"^(\w+_TAG) = '([^']*)'$", re.MULTILINE)


def _installer_script(installer: Path = INSTALLER) -> str:
    """Return the Python source inside the installer's GHPython component."""
    content = installer.read_text(encoding="utf-8-sig")
    return html.unescape(re.search(r'<item name="CodeInput"[^>]*>(.*?)</item>', content, re.DOTALL).group(1))


def _requirements(installer: Path) -> list:
    """Return the lines of the installer's 'requirements' panel."""
    content = installer.read_text(encoding="utf-8-sig")
    panel = re.search(r">requirements</item>.*?<item name=\"UserText\"[^>]*>(.*?)</item>", content, re.DOTALL)
    return html.unescape(panel.group(1)).split()


def _installer_functions(**namespace) -> dict:
    """Return the download functions of the installer. The whole script needs IronPython 2.7 and Rhino."""
    script = _installer_script()
    for name in (
        "copy_repo_contents_to_site_packages",
        "get_files_from_github_repo",
        "copy_grasshopper_components_to_UserObjects",
        "install_honeybee_ph",
    ):
        exec(re.search(r"^def {}\(.*?(?=^\S(?!:$))".format(name), script, re.DOTALL | re.MULTILINE).group(0), namespace)
    return namespace


def _pip_install(installer: Path, exit_status: int):
    """Return the installer's 'pip_install' function, with a pip that ends with this exit status."""

    class MacPopen:
        """IronPython on macOS leaves 'returncode' at None. Only 'wait' returns the exit status."""

        returncode = None

        def __init__(self, *_, **__):
            pass

        def communicate(self):
            return "", "ERROR: No matching distribution found for xlwings"

        def wait(self):
            return exit_status

    script = re.sub(r"^( *)print (?!\()(.*)$", r"\1print(\2)", _installer_script(installer), flags=re.MULTILINE)
    namespace = {
        "os": SimpleNamespace(name="posix", environ={}, listdir=os.listdir),
        "subprocess": SimpleNamespace(Popen=MacPopen, PIPE=subprocess.PIPE),
    }
    first, last = script.index("def run_pip_command("), script.index("def copy_repo_contents_to_site_packages(")
    exec(script[first:last], namespace)
    return namespace["pip_install"]


def _update_installer(path: Path, *flags: str) -> subprocess.CompletedProcess:
    script = ROOT / "scripts" / "update_installer_ghx.py"
    return subprocess.run(
        [sys.executable, str(script), "--installer-path", str(path), *flags], capture_output=True, text=True
    )


def test_the_installer_names_the_release_of_the_components():
    """The release workflow runs this again after it bumps the version."""
    release = RELEASE_VERSION.split()[-1]
    assert dict(TAG_LINE.findall(_installer_script()))["HBPH_GH_TAG"] == release, (
        "hbph_installer.ghx must download the components of {0}. Run: "
        "python scripts/update_installer_ghx.py --release-version={1}".format(release, release[1:])
    )


def test_the_installer_downloads_no_branch():
    script = _installer_script()
    assert "refs/heads" not in script
    assert all(re.fullmatch(r"v\d+\.\d+\.\d+", tag) for _, tag in TAG_LINE.findall(script))


def test_the_installer_pins_the_libraries_exactly():
    """With '>=', pip gives a new user untested versions, and keeps a newer library when a user goes back."""
    pinned = [line for line in _requirements(INSTALLER) if "==" in line]
    assert [re.sub(r"==\d+\.\d+\.\d+$", "", line) for line in pinned] == ["honeybee-ph", "PHX[all]", "PH-units"]
    # -- Only the release workflow sets this, before it tags: the versions that its worker tests ran with.
    tested = os.environ.get("TESTED_LIBRARIES")
    assert tested is None or pinned == tested.split(), "The installer does not pin the tested versions: " + tested


def test_the_release_notes_list_what_the_installer_installs():
    """They listed honeybee-ref, which the installer has never installed (#157)."""
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    table = workflow.split("| Package | Version |")[1]
    listed = re.findall(r"^ *\| ([^|]+) \|.*\|$", table, re.MULTILINE)
    pinned = [re.split(r"\[|==", line)[0] for line in _requirements(INSTALLER) if "==" in line]
    assert listed == pinned + ["Honeybee-PH+ components", "PH_GH_Component_IO"]


def test_no_component_installs_honeybee_ph():
    """Only the installer of a release does. The 'HBPH Installer' component took everything from 'main' (#159)."""
    folder = ROOT / "honeybee_grasshopper_ph"
    installs = re.compile(r"""['"]pip['"]|github\.com/\S+/archive/""")
    found = [path.name for path in folder.glob("user_objects/*") if "installer" in path.name.lower()]
    found += [path.name for path in folder.glob("src/*.py") if installs.search(path.read_text(encoding="utf-8"))]
    assert not found, (
        "{} must not be released. Delete it from user_objects and src, and from the Grasshopper UserObjects folder of "
        "your Rhino: the scrape copies it from there.".format(found)
    )


def test_the_release_script_pins_the_libraries_exactly(tmp_path):
    """Ladybug Tools installs its own ladybug-rhino, so the installer must not replace it with an older one."""
    installer = tmp_path / "installer.ghx"
    content = INSTALLER.read_text(encoding="utf-8-sig")
    installer.write_text(content.replace("honeybee-ph==", "honeybee-ph&gt;="), encoding="utf-8")
    flags = ("--honeybee-ph=9.1", "--phx=9.2", "--ph-units=9.3", "--ladybug-rhino=9.4", "--plotly=9.5")
    assert _update_installer(installer, *flags).returncode == 0
    assert _requirements(installer) == [
        "plotly>=9.5",
        "ladybug-rhino>=9.4",
        "honeybee-ph==9.1",
        "PHX[all]==9.2",
        "PH-units==9.3",
    ]


def test_the_release_script_writes_the_tags(tmp_path):
    installer = tmp_path / "installer.ghx"
    shutil.copy(INSTALLER, installer)
    flags = ("--release-version=9.8.7", "--hbph-plus-tag=v6.5.4", "--ph-gh-io-tag=v3.2.1")
    assert _update_installer(installer, *flags).returncode == 0
    assert TAG_LINE.findall(installer.read_text(encoding="utf-8-sig")) == [
        ("HBPH_GH_TAG", "v9.8.7"),
        ("HBPH_PLUS_GH_TAG", "v6.5.4"),
        ("PH_GH_IO_TAG", "v3.2.1"),
    ]


@pytest.mark.parametrize(
    "constant, flag",
    [
        ("HBPH_GH_TAG", "--release-version=9.8.7"),
        ("HBPH_PLUS_GH_TAG", "--hbph-plus-tag=v9.8.7"),
        ("PH_GH_IO_TAG", "--ph-gh-io-tag=v9.8.7"),
    ],
)
def test_the_release_script_stops_without_a_tag_line(tmp_path, constant, flag):
    installer = tmp_path / "installer.ghx"
    content = INSTALLER.read_text(encoding="utf-8-sig").replace(constant + " = ", "RENAMED = ")
    installer.write_text(content, encoding="utf-8")
    result = _update_installer(installer, flag)
    assert result.returncode == 1
    assert constant in result.stdout
    assert installer.read_text(encoding="utf-8") == content


def test_the_release_script_refuses_an_empty_tag(tmp_path):
    """A failed lookup in the workflow gives an empty value."""
    installer = tmp_path / "installer.ghx"
    shutil.copy(INSTALLER, installer)
    assert _update_installer(installer, "--hbph-plus-tag=").returncode != 0
    assert installer.read_bytes() == INSTALLER.read_bytes()


def test_each_repo_is_downloaded_from_its_own_tag(tmp_path, monkeypatch):
    site_packages, user_objects = tmp_path / "site-packages", tmp_path / "user_objects"
    site_packages.mkdir()
    user_objects.mkdir()
    urls = []

    def _download(url, folder, file_name, mkdir=False):
        """Write a zip laid out as GitHub does: the folder of tag 'v9.8.7' is '<repo>-9.8.7'."""
        urls.append(url)
        repo, ref = re.fullmatch(r"https://github\.com/PH-Tools/(\w+)/archive/refs/tags/(.+)\.zip", url).groups()
        top = "{}-{}".format(repo, re.sub(r"^v(?=\d)", "", ref))
        with zipfile.ZipFile(os.path.join(folder, file_name), "w") as zip_file:
            zip_file.writestr("{}/".format(top), "")
            zip_file.writestr("{}/{}/user_objects/{}.ghuser".format(top, repo, repo), ref)

    monkeypatch.setattr(futil, "download_file_by_name", _download)
    installer = _installer_functions(
        HBPH_GH_TAG="v9.8.7",
        HBPH_PLUS_GH_TAG="v6.5.4",
        PH_GH_IO_TAG="v3.2.1",
        os=os,
        zipfile=zipfile,
        futil=futil,
        hb_folders=SimpleNamespace(python_package_path=str(site_packages)),
        lbt_gh=SimpleNamespace(give_popup_message=lambda *_: None),
        UserObjectFolders=[str(user_objects)],
    )

    installer["install_honeybee_ph"]([], "", str(site_packages))

    assert urls == [
        "https://github.com/PH-Tools/honeybee_grasshopper_ph/archive/refs/tags/v9.8.7.zip",
        "https://github.com/PH-Tools/honeybee_grasshopper_ph_plus/archive/refs/tags/v6.5.4.zip",
        "https://github.com/PH-Tools/PH_GH_Component_IO/archive/refs/tags/v3.2.1.zip",
    ]
    for repo, tag in (("honeybee_grasshopper_ph", "v9.8.7"), ("honeybee_grasshopper_ph_plus", "v6.5.4")):
        assert (user_objects / repo / "{}.ghuser".format(repo)).read_text() == tag
    assert [path.name for path in site_packages.iterdir()] == ["PH_GH_Component_IO"]


@pytest.mark.parametrize("installer", [INSTALLER, INSTALLER_V1], ids=lambda path: path.stem)
def test_the_installer_stops_when_pip_fails_on_an_installed_package(tmp_path, installer):
    """PHX is there already, but pip could not download an extra of 'PHX[all]' (#103)."""
    (tmp_path / "phx-2.1.81.dist-info").mkdir()
    with pytest.raises(Exception, match=r"Failed to install PHX\[all\]==2\.1\.81"):
        _pip_install(installer, exit_status=1)("PHX[all]==2.1.81", "python", str(tmp_path), _env={"PYTHONHOME": ""})


@pytest.mark.parametrize("installer", [INSTALLER, INSTALLER_V1], ids=lambda path: path.stem)
def test_the_installer_accepts_a_pip_that_worked(tmp_path, installer, capsys):
    """An installer that reads 'returncode' stops every installation on macOS."""
    (tmp_path / "phx-2.1.81.dist-info").mkdir()
    _pip_install(installer, exit_status=0)("PHX[all]==2.1.81", "python", str(tmp_path), _env={"PYTHONHOME": ""})
    assert "successfully installed" in capsys.readouterr().out
