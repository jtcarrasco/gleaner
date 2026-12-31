"""The store files agree with each other and with the app."""
import configparser
import json
import re
import shutil
import subprocess
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from gleaner.paths import APP_ID

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "data" / f"{APP_ID}.desktop"
METAINFO = ROOT / "data" / f"{APP_ID}.metainfo.xml"
MANIFEST = ROOT / "flatpak" / f"{APP_ID}.yml"
ICON = ROOT / "data/icons/hicolor/scalable/apps" / f"{APP_ID}.svg"


def test_desktop_file():
    entry = configparser.ConfigParser(interpolation=None)
    entry.optionxform = str
    entry.read(DESKTOP)
    entry = entry["Desktop Entry"]
    assert (entry["Exec"], entry["Icon"], entry["Terminal"]) == ("gleaner", APP_ID, "false")


def test_metainfo_matches_the_project():
    root = ET.parse(METAINFO).getroot()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert root.findtext("id") == APP_ID
    assert root.findtext("launchable") == DESKTOP.name
    assert root.find("releases/release").get("version") == project["version"]
    assert "Not affiliated with or endorsed by the FreshRSS project" in " ".join(root.find("description").itertext())


@pytest.mark.skipif(not shutil.which("appstreamcli"), reason="appstreamcli not installed")
def test_metainfo_is_valid():
    result = subprocess.run(["appstreamcli", "validate", "--strict", "--no-net", METAINFO], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout


@pytest.mark.skipif(not shutil.which("desktop-file-validate"), reason="desktop-file-validate not installed")
def test_desktop_file_is_valid():
    result = subprocess.run(["desktop-file-validate", DESKTOP], capture_output=True, text=True)
    assert (result.returncode, result.stdout) == (0, "")


def test_icon_is_square():
    assert ET.parse(ICON).getroot().get("viewBox") == "0 0 128 128"


def test_sandbox_permissions_are_exactly_the_planned_ones():
    lines = re.search(r"^finish-args:\n((?:  .*\n)+)", MANIFEST.read_text(), re.M)[1]
    assert set(re.findall(r"^  - (\S+)", lines, re.M)) == {
        "--share=network", "--share=ipc", "--socket=wayland", "--socket=fallback-x11", "--device=dri",
        "--talk-name=org.freedesktop.secrets", "--talk-name=org.freedesktop.Notifications"}


def test_every_dependency_is_bundled_for_both_architectures():
    sources = json.loads((ROOT / "flatpak/python-deps.json").read_text())["sources"]
    for arch in ("x86_64", "aarch64"):
        names = {Path(s["url"]).name.split("-")[0].lower() for s in sources if arch in s.get("only-arches", [arch])}
        assert names == {"keyring", "secretstorage", "jeepney", "cryptography", "cffi", "pycparser",
                         "jaraco_classes", "jaraco.classes", "jaraco_context", "jaraco_functools",
                         "more_itertools"} - ({"jaraco_classes"} if "jaraco.classes" in names else {"jaraco.classes"})
    assert all(re.fullmatch("[0-9a-f]{64}", s["sha256"]) for s in sources)
