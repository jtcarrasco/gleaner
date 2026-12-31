"""Colors and notifications on a Mac."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPalette

from gleaner.paths import APP_ID

ON_MAIN_THREAD = True  # Qt's palette may only be read there


def read_appearance() -> tuple[str, str]:
    scheme = {Qt.ColorScheme.Dark: "dark", Qt.ColorScheme.Light: "light"}.get(QGuiApplication.styleHints().colorScheme(), "")
    return scheme, QGuiApplication.palette().color(QPalette.ColorRole.Accent).name()


def _center():
    """macOS's notification center, or None when not running as Gleaner.app:
    macOS ends a process that asks for it without being an app."""
    from Foundation import NSBundle
    if NSBundle.mainBundle().bundleIdentifier() != APP_ID:
        return None
    from UserNotifications import UNUserNotificationCenter
    return UNUserNotificationCenter.currentNotificationCenter()


def request_permission(done) -> None:
    """Calls done("") if notifications are allowed, else with the reason, from
    any thread. macOS asks the user only the first time."""
    center = _center()
    if center is None:
        done("Notifications only work in the installed app.")
        return
    from UserNotifications import UNAuthorizationOptionAlert
    center.requestAuthorizationWithOptions_completionHandler_(
        UNAuthorizationOptionAlert,
        lambda allowed, error: done("" if allowed else "Notifications are off for Gleaner in System Settings."))


def send_notification(count: int, replaces: int) -> int:
    center = _center()
    if center is None:
        return 0
    from UserNotifications import UNMutableNotificationContent, UNNotificationRequest
    content = UNMutableNotificationContent.alloc().init()
    content.setTitle_("1 new article" if count == 1 else f"{count} new articles")
    # The same name each time, so a new one replaces the last.
    center.addNotificationRequest_withCompletionHandler_(
        UNNotificationRequest.requestWithIdentifier_content_trigger_("new-articles", content, None), None)
    return 0
