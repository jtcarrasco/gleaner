"""Colors and notifications on Linux, over D-Bus. Desktop calls these on one
worker thread."""
import logging

from jeepney import DBusAddress, new_method_call
from jeepney.io.blocking import open_dbus_connection
from jeepney.wrappers import unwrap_msg

from gleaner.paths import APP_ID

log = logging.getLogger(__name__)
ON_MAIN_THREAD = False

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
