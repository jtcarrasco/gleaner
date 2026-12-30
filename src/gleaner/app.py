import logging
import signal
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from gleaner.bridge import Backend
from gleaner.paths import APP_ID

QML_DIR = Path(__file__).parent / "qml"


def create_engine(backend: Backend, on_warnings=None) -> QQmlApplicationEngine:
    engine = QQmlApplicationEngine()
    if on_warnings:
        engine.warnings.connect(lambda warnings: on_warnings([w.toString() for w in warnings]))
    engine.setInitialProperties({"backend": backend})
    engine.load(QML_DIR / "Main.qml")
    return engine


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="gleaner: %(message)s")
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    application = QGuiApplication(sys.argv)
    application.setApplicationName("gleaner")
    application.setApplicationDisplayName("Gleaner")
    application.setDesktopFileName(APP_ID)
    backend = Backend()
    engine = create_engine(backend)
    if not engine.rootObjects():
        return 1
    status = application.exec()
    backend.shutdown()
    del engine  # the views go before the object they use
    return status
