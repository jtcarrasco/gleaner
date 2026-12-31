import json
import logging
import os
import signal
import sys
from pathlib import Path

from PySide6 import QtQuick  # noqa: F401  (makes the root object a QQuickWindow)
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QWindow
from PySide6.QtQml import QQmlApplicationEngine

from gleaner import paths
from gleaner.backend import save_json_atomic
from gleaner.bridge import Backend
from gleaner.desktop import Desktop
from gleaner.instance import SingleInstance

QML_DIR = Path(__file__).parent / "qml"
log = logging.getLogger(__name__)


def create_engine(backend: Backend, desktop: Desktop, on_warnings=None, size=None) -> QQmlApplicationEngine:
    engine = QQmlApplicationEngine()
    if on_warnings:
        engine.warnings.connect(lambda warnings: on_warnings([w.toString() for w in warnings]))
    engine.setInitialProperties({"backend": backend, "desktop": desktop, **(size or {})})
    engine.load(QML_DIR / "Main.qml")
    return engine


# ---------------------------------------------------------------- window

def _window_path() -> Path:
    return paths.state_dir() / "window.json"


def load_window() -> dict:
    """{"width", "height", "maximized"} from last time, or {}."""
    try:
        saved = json.loads(_window_path().read_text(encoding="utf-8"))
        width, height = saved["width"], saved["height"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    if not all(type(n) is int and 300 <= n <= 20000 for n in (width, height)):
        return {}
    return {"width": width, "height": height, "maximized": saved.get("maximized") is True}


def save_window(width: int, height: int, maximized: bool) -> None:
    try:
        save_json_atomic(_window_path(), {"width": width, "height": height, "maximized": maximized})
    except OSError as exc:
        log.warning("couldn't save the window size: %s", exc)


def raise_window(window: QWindow, token: str) -> None:
    if token:
        os.environ["XDG_ACTIVATION_TOKEN"] = token  # Wayland only lets a window forward with one
    window.setWindowStates(window.windowStates() & ~Qt.WindowState.WindowMinimized)
    window.setVisible(True)  # show() would also un-maximize it
    window.raise_()
    window.requestActivate()


# ---------------------------------------------------------------- main

def mac_setup(application: QGuiApplication) -> None:
    # Macs let Tab reach only text fields and lists unless a system setting is
    # on. Gleaner has to work without a mouse either way.
    application.styleHints().setTabFocusBehavior(Qt.TabFocusBehavior.TabFocusAllControls)


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="gleaner: %(message)s")
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    token = os.environ.get("XDG_ACTIVATION_TOKEN", "")  # Qt clears it on start
    application = QGuiApplication(sys.argv)
    application.setApplicationName("gleaner")
    application.setApplicationDisplayName("Gleaner")
    application.setDesktopFileName(paths.APP_ID)
    if paths.MAC:
        mac_setup(application)

    instance = SingleInstance()
    if not instance.claim(token):
        return 0

    backend, desktop = Backend(), Desktop()
    desktop.refreshAppearance()
    saved = load_window()
    maximized = saved.pop("maximized", False)
    engine = create_engine(backend, desktop, size=saved)
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    if maximized:
        window.showMaximized()
    instance.activated.connect(lambda token: raise_window(window, token))

    normal = {"width": window.width(), "height": window.height()}

    def remember_size():
        if window.visibility() == QWindow.Visibility.Windowed:
            normal.update(width=window.width(), height=window.height())
    window.widthChanged.connect(remember_size)
    window.heightChanged.connect(remember_size)
    state = {"maximized": maximized}

    def remember_state(visibility):
        if visibility in (QWindow.Visibility.Windowed, QWindow.Visibility.Maximized):
            state["maximized"] = visibility == QWindow.Visibility.Maximized
    window.visibilityChanged.connect(remember_state)

    status = application.exec()
    save_window(normal["width"], normal["height"], state["maximized"])
    instance.close()
    backend.shutdown()
    if paths.MAC:
        # Python would wait here for a load that waits for the Keychain prompt.
        logging.shutdown()
        os._exit(status)
    del window, engine  # the views go before the objects they use
    return status
