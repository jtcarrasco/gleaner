# PyInstaller recipe for Gleaner.app. Run it through macos/build.sh.
import re
import tomllib
from pathlib import Path

root = Path(SPECPATH).parent
version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]

a = Analysis(
  [str(root / "macos/launch.py")],
  pathex=[str(root / "src")],
  datas=[(str(root / "src/gleaner/qml"), "gleaner/qml"), (str(root / "LICENSE"), ".")],
  excludes=["tkinter", "jeepney", "secretstorage", "cryptography", "pytest", "PySide6.QtWidgets", "PySide6.QtTest"],
)

# Gleaner uses Qt Quick and the Basic controls. The rest of what comes along
# with Qt's QML is never loaded.
unused = re.compile(r"/(QtQuick/(Controls/(Material|Universal|Imagine|Fusion|FluentWinUI3|iOS|macOS|designer)|"
                    r"VirtualKeyboard|Dialogs|Particles|LocalStorage|NativeStyle|Pdf|Scene2D|Scene3D|tooling)|"
                    r"QtTest|QtWebEngine|QtWebView|QtMultimedia|Qt/labs|Assets)/|/translations/")
a.binaries = [entry for entry in a.binaries if not unused.search(entry[0])]
a.datas = [entry for entry in a.datas if not unused.search(entry[0])]

exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Gleaner", console=False, target_arch="arm64")
app = BUNDLE(
  COLLECT(exe, a.binaries, a.datas, name="Gleaner"),
  name="Gleaner.app",
  icon=str(root / "build/Gleaner.icns"),
  bundle_identifier="com.jtcarrasco.Gleaner",
  version=version,
  info_plist={
    "CFBundleVersion": version,
    "LSMinimumSystemVersion": "13.0",
    "LSApplicationCategoryType": "public.app-category.news",
    "NSLocalNetworkUsageDescription":
      "Gleaner connects to your FreshRSS server, which may be on your local network.",
  },
)
