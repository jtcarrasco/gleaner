"""Colors and notifications on a Mac."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPalette

ON_MAIN_THREAD = True  # Qt's palette may only be read there


def read_appearance() -> tuple[str, str]:
    scheme = {Qt.ColorScheme.Dark: "dark", Qt.ColorScheme.Light: "light"}.get(QGuiApplication.styleHints().colorScheme(), "")
    return scheme, QGuiApplication.palette().color(QPalette.ColorRole.Accent).name()


def send_notification(count: int, replaces: int) -> int:
    return 0
