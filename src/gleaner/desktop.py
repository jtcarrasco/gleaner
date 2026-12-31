"""What Gleaner asks of the desktop: its colors, and notifications. Both go
over D-Bus on a worker thread, and both are optional: a desktop without them
just gets the defaults."""
import json
import logging

from jeepney import DBusAddress, new_method_call
from jeepney.io.blocking import open_dbus_connection
from jeepney.wrappers import unwrap_msg
from PySide6.QtCore import Property, QObject, Qt, QThreadPool, Signal, Slot

from gleaner import paths
from gleaner.backend import save_json_atomic
from gleaner.paths import APP_ID

log = logging.getLogger(__name__)

_SETTINGS = DBusAddress("/org/freedesktop/portal/desktop", bus_name="org.freedesktop.portal.Desktop",
                        interface="org.freedesktop.portal.Settings")
_NOTIFICATIONS = DBusAddress("/org/freedesktop/Notifications", bus_name="org.freedesktop.Notifications",
                             interface="org.freedesktop.Notifications")


# One connection for as long as the app runs: GNOME takes a notification down
# when its sender disconnects. Only Desktop's single worker thread uses it.
_connection = None


def _call(address, method, signature, args):
    global _connection
    if _connection is None:
        _connection = open_dbus_connection(bus="SESSION")
    try:
        reply = _connection.send_and_get_reply(new_method_call(address, method, signature, args), timeout=3)
    except Exception:
        _connection.close()
        _connection = None
        raise
    return unwrap_msg(reply)


def _setting(key):
    """One appearance setting, or None when the desktop doesn't publish it."""
    try:
        value = _call(_SETTINGS, "Read", "ss", ("org.freedesktop.appearance", key))[0]
    except Exception as exc:  # no bus, no portal, no such setting
        log.debug("no %s: %s", key, exc)
        return None
    # A variant arrives as (signature, value), and Read wraps it twice.
    while isinstance(value, tuple) and len(value) == 2 and isinstance(value[0], str):
        value = value[1]
    return value


def read_appearance() -> tuple[str, str]:
    """("dark" | "light" | "", "#rrggbb" | ""); empty when not set."""
    scheme = {1: "dark", 2: "light"}.get(_setting("color-scheme"), "")
    rgb = _setting("accent-color")
    valid = isinstance(rgb, tuple) and len(rgb) == 3 and all(isinstance(c, float) and 0 <= c <= 1 for c in rgb)
    return scheme, "#" + "".join(f"{round(c * 255):02x}" for c in rgb) if valid else ""


def send_notification(count: int, replaces: int) -> int:
    text = "1 new article" if count == 1 else f"{count} new articles"
    return _call(_NOTIFICATIONS, "Notify", "susssasa{sv}i",
                 ("Gleaner", replaces, APP_ID, "Gleaner", text, [], {"desktop-entry": ("s", APP_ID)}, -1))[0]


class Desktop(QObject):
    appearanceChanged = Signal()
    notifyNewChanged = Signal()
    _read = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scheme = self._accent = ""
        self._last_notification = 0
        # One at a time: each notification replaces the one before it.
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._read.connect(self._set_appearance, Qt.ConnectionType.QueuedConnection)
        self._notify_new = self._load().get("notifyNew") is True

    # ---- Appearance

    @Property(str, notify=appearanceChanged)
    def scheme(self):
        return self._scheme

    @Property(str, notify=appearanceChanged)
    def accent(self):
        return self._accent

    @Slot(str, str)
    def _set_appearance(self, scheme, accent):
        if (scheme, accent) != (self._scheme, self._accent):
            self._scheme, self._accent = scheme, accent
            self.appearanceChanged.emit()

    @Slot()
    def refreshAppearance(self):
        def task():
            try:
                self._read.emit(*read_appearance())
            except RuntimeError:
                pass  # the app is closing
        self._pool.start(task)

    # ---- Notifications

    def _path(self):
        return paths.config_dir() / "settings.json"

    def _load(self) -> dict:
        try:
            settings = json.loads(self._path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return settings if isinstance(settings, dict) else {}

    def _save(self):
        try:
            save_json_atomic(self._path(), {"notifyNew": self._notify_new})
        except OSError as exc:
            log.warning("couldn't save the settings: %s", exc)

    def _get_notify_new(self):
        return self._notify_new

    def _set_notify_new(self, value):
        if value != self._notify_new:
            self._notify_new = value
            self._save()
            self.notifyNewChanged.emit()

    notifyNew = Property(bool, _get_notify_new, _set_notify_new, notify=notifyNewChanged)

    @Slot(int)
    def notify(self, count):
        def task():
            try:
                self._last_notification = send_notification(count, self._last_notification)
            except Exception as exc:
                log.warning("couldn't show a notification: %s", type(exc).__name__)
        self._pool.start(task)
