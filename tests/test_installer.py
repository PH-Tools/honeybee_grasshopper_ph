# -*- coding: utf-8 -*-
"""The installer downloads the components of its own release, not those on 'main'."""

import html
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

from ladybug import futil

from honeybee_ph_rhino._component_info_ import RELEASE_VERSION

ROOT = Path(__file__).resolve().parent.parent
INSTALLER = ROOT / "hbph_installer.ghx"
TAG_LINE = re.compile(r"^HBPH_GH_TAG = '([^']*)'$", re.MULTILINE)


def _installer_script() -> str:
    """Return the Python source inside the installer's GHPython component."""
    content = INSTALLER.read_text(encoding="utf-8-sig")
    return html.unescape(re.search(r'<item name="CodeInput"[^>]*>(.*?)</item>', content, re.DOTALL).group(1))


def _installer_functions(**namespace) -> dict:
    """Return the download functions of the installer. The whole script needs IronPython 2.7 and Rhino."""
    script = _installer_script().replace('print "- " * 50', "")
    for name in (
        "copy_repo_contents_to_site_packages",
        "get_files_from_github_repo",
        "copy_grasshopper_components_to_UserObjects",
        "install_honeybee_ph",
    ):
        exec(re.search(r"^def {}\(.*?(?=^\S(?!:$))".format(name), script, re.DOTALL | re.MULTILINE).group(0), namespace)
    return namespace


def _update_installer(path: Path, version: str) -> subprocess.CompletedProcess:
    script = ROOT / "scripts" / "update_installer_ghx.py"
    return subprocess.run(
        [sys.executable, str(script), "--installer-path", str(path), "--release-version", version],
        capture_output=True,
        text=True,
    )


def test_the_installer_names_the_release_of_the_components():
    """The release workflow runs this again after it bumps the version."""
    release = RELEASE_VERSION.split()[-1]
    assert TAG_LINE.findall(_installer_script()) == [release], (
        "hbph_installer.ghx must download the components of {0}. Run: "
        "python scripts/update_installer_ghx.py --release-version={1}".format(release, release[1:])
    )


def test_the_release_script_writes_the_tag(tmp_path):
    installer = tmp_path / "installer.ghx"
    shutil.copy(INSTALLER, installer)
    assert _update_installer(installer, "9.8.7").returncode == 0
    assert TAG_LINE.findall(installer.read_text(encoding="utf-8-sig")) == ["v9.8.7"]


def test_the_release_script_stops_without_a_tag_line(tmp_path):
    installer = tmp_path / "installer.ghx"
    content = INSTALLER.read_text(encoding="utf-8-sig").replace("HBPH_GH_TAG = ", "RENAMED = ")
    installer.write_text(content, encoding="utf-8")
    result = _update_installer(installer, "9.8.7")
    assert result.returncode == 1
    assert "HBPH_GH_TAG" in result.stdout
    assert installer.read_text(encoding="utf-8") == content


def test_the_components_are_downloaded_from_the_tag(tmp_path, monkeypatch):
    """The sibling repos have their own tags, so they stay on 'main'."""
    site_packages, user_objects = tmp_path / "site-packages", tmp_path / "user_objects"
    site_packages.mkdir()
    user_objects.mkdir()
    urls = []

    def _download(url, folder, file_name, mkdir=False):
        """Write a zip laid out as GitHub does: the folder of tag 'v9.8.7' is '<repo>-9.8.7'."""
        urls.append(url)
        repo, ref = re.fullmatch(r"https://github\.com/PH-Tools/(\w+)/archive/refs/\w+/(.+)\.zip", url).groups()
        top = "{}-{}".format(repo, re.sub(r"^v(?=\d)", "", ref))
        with zipfile.ZipFile(os.path.join(folder, file_name), "w") as zip_file:
            zip_file.writestr("{}/".format(top), "")
            zip_file.writestr("{}/{}/user_objects/{}.ghuser".format(top, repo, repo), ref)

    monkeypatch.setattr(futil, "download_file_by_name", _download)
    installer = _installer_functions(
        os=os,
        zipfile=zipfile,
        futil=futil,
        hb_folders=SimpleNamespace(python_package_path=str(site_packages)),
        lbt_gh=SimpleNamespace(give_popup_message=lambda *_: None),
        UserObjectFolders=[str(user_objects)],
    )

    installer["install_honeybee_ph"]([], "v9.8.7", "", str(site_packages))

    assert urls == [
        "https://github.com/PH-Tools/honeybee_grasshopper_ph/archive/refs/tags/v9.8.7.zip",
        "https://github.com/PH-Tools/honeybee_grasshopper_ph_plus/archive/refs/heads/main.zip",
        "https://github.com/PH-Tools/PH_GH_Component_IO/archive/refs/heads/main.zip",
    ]
    component = user_objects / "honeybee_grasshopper_ph" / "honeybee_grasshopper_ph.ghuser"
    assert component.read_text() == "v9.8.7"
    assert [path.name for path in site_packages.iterdir()] == ["PH_GH_Component_IO"]
