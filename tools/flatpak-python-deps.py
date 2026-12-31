#!/usr/bin/env python3
"""Write flatpak/python-deps.json: the app's Python dependencies as pinned
wheels from PyPI. PySide6 comes from the base app. Run after changing a
version here or moving to a runtime with another Python."""
import json
import re
import urllib.request
from pathlib import Path

PYTHON = "cp313"   # org.kde.Platform 6.11
PACKAGES = {"keyring": "25.7.0", "SecretStorage": "3.5.0", "jeepney": "0.9.0", "cryptography": "51.0.1",
            "cffi": "2.1.1", "pycparser": "3.12", "jaraco.classes": "3.4.0", "jaraco.context": "6.1.2",
            "jaraco.functools": "4.6.0", "more-itertools": "11.2.1"}


def pick(files, arch):
    wheels = [f for f in files if f["packagetype"] == "bdist_wheel"]
    pure = [f for f in wheels if f["filename"].endswith("-none-any.whl")]
    if pure:
        return pure[0]
    fits = [f for f in wheels if arch in f["filename"] and "manylinux" in f["filename"]
            and re.search(rf"-({PYTHON}-{PYTHON}|cp311-abi3)-", f["filename"])]
    return sorted(fits, key=lambda f: f["filename"])[0]


sources = []
for name, version in PACKAGES.items():
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=20) as response:
        files = json.load(response)["urls"]
    chosen = {arch: pick(files, arch) for arch in ("x86_64", "aarch64")}
    same = chosen["x86_64"] is chosen["aarch64"]
    for arch, f in chosen.items():
        source = {"type": "file", "url": f["url"], "sha256": f["digests"]["sha256"]}
        if not same:
            source["only-arches"] = [arch]
        sources.append(source)
        if same:
            break

module = {"name": "python-deps", "buildsystem": "simple",
          "build-commands": ['pip3 install --no-index --no-deps --prefix="${FLATPAK_DEST}" *.whl'], "sources": sources}
target = Path(__file__).resolve().parents[1] / "flatpak" / "python-deps.json"
target.write_text(json.dumps(module, indent=2) + "\n")
print(f"{len(sources)} files written to {target}")
