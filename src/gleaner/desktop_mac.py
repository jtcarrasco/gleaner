"""Colors and notifications on a Mac."""
import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPalette

from gleaner.paths import APP_ID

log = logging.getLogger(__name__)

WAITING = ("macOS hasn't allowed notifications yet. Choose Allow when it asks, or turn them on for Gleaner "
           "in System Settings.")
REFUSED = "Notifications are off for Gleaner in System Settings."
FAILED = "macOS couldn't turn on notifications for Gleaner."
NOT_INSTALLED = "Notifications only work in the installed app."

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
    """Have macOS ask the user, which it does only the first time. Calls
    done(problem) from any thread: "" when notifications are allowed."""
    center = _center()
    if center is None:
        done(NOT_INSTALLED)
        return
    from UserNotifications import UNAuthorizationOptionAlert

    def answered(allowed, error):
        if allowed:
            done("")
        elif error is None or (error.domain(), error.code()) == ("UNErrorDomain", 1):  # not allowed
            done(REFUSED)
        else:
            log.warning("notifications failed: %s %s", error.domain(), error.code())
            done(FAILED)
    center.requestAuthorizationWithOptions_completionHandler_(UNAuthorizationOptionAlert, answered)


def check_permission(done) -> None:
    """Like request_permission, but never asks the user."""
    center = _center()
    if center is None:
        done(NOT_INSTALLED)
        return
    center.getNotificationSettingsWithCompletionHandler_(
        lambda settings: done({0: WAITING, 1: REFUSED}.get(settings.authorizationStatus(), "")))


def send_notification(count: int, replaces: int) -> int:
    center = _center()
    if center is None:
        return 0
    from UserNotifications import UNMutableNotificationContent, UNNotificationRequest
    content = UNMutableNotificationContent.alloc().init()
    content.setTitle_("1 new article" if count == 1 else f"{count} new articles")

    def sent(error):
        if error is not None:
            log.warning("couldn't show a notification: %s %s", error.domain(), error.code())
    # The same name each time, so a new one replaces the last.
    center.addNotificationRequest_withCompletionHandler_(
        UNNotificationRequest.requestWithIdentifier_content_trigger_("new-articles", content, None), sent)
    return 0
