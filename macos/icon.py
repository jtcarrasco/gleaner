"""Draw Gleaner.icns from the app's SVG: python macos/icon.py <out.icns>.
The tile is scaled to Apple's grid, 824 of 1024 pixels."""
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

SVG = Path(__file__).parent.parent / "data/icons/hicolor/scalable/apps/com.jtcarrasco.Gleaner.svg"
application = QGuiApplication(["icon", "-platform", "offscreen"])
renderer = QSvgRenderer(str(SVG))
with tempfile.TemporaryDirectory() as folder:
    iconset = Path(folder, "Gleaner.iconset")
    iconset.mkdir()
    for points in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            size = points * scale
            image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            whole = size * (824 / 1024) * (128 / 112)   # the tile is 112 of the SVG's 128
            renderer.render(painter, QRectF((size - whole) / 2, (size - whole) / 2, whole, whole))
            painter.end()
            image.save(str(iconset / f"icon_{points}x{points}{'@2x' if scale == 2 else ''}.png"))
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", sys.argv[1]], check=True)
