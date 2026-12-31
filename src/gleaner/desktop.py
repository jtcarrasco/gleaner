"""What Gleaner asks of the desktop: its colors, and notifications. Both are
optional: a desktop without them just gets the defaults."""
import json
import logging
import sys

from PySide6.QtCore import Property, QObject, Qt, QThreadPool, Signal, Slot

from gleaner import paths
from gleaner.backend import save_json_atomic

if sys.platform == "darwin":
    from gleaner import desktop_mac as platform
else:
    from gleaner import desktop_linux as platform

log = logging.getLogger(__name__)


class Desktop(QObject):
    appearanceChanged = Signal()
    notifyNewChanged = Signal()
    notifyHintChanged = Signal()
    _read = Signal(str, str)
    _permission = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scheme = self._accent = ""
        self._last_notification = 0
        # One at a time: each notification replaces the one before it.
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._read.connect(self._set_appearance, Qt.ConnectionType.QueuedConnection)
        self._permission.connect(self._take_permission, Qt.ConnectionType.QueuedConnection)
        self._notify_hint = ""
        self._notify_new = self._load().get("notifyNew") is True

    @Property(bool, constant=True)
    def mac(self):
        return paths.MAC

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
                self._read.emit(*platform.read_appearance())
            except RuntimeError:
                pass  # the app is closing
        if self._notify_new and paths.MAC:
            self._permission_from(platform.check_permission)   # it can be taken back in System Settings
        if platform.ON_MAIN_THREAD:
            task()
        else:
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
            self._set_hint("")
            if value and paths.MAC:
                self._set_hint(platform.WAITING)
                self._permission_from(platform.request_permission)

    notifyNew = Property(bool, _get_notify_new, _set_notify_new, notify=notifyNewChanged)

    def _permission_from(self, source):
        def done(problem):
            try:
                self._permission.emit(problem)
            except RuntimeError:
                pass  # the app is closing
        source(done)

    @Slot(str)
    def _take_permission(self, problem):
        if not self._notify_new:
            return
        self._set_hint(problem)
        if problem and problem != platform.WAITING:
            # Off for now, but not saved: the choice was the user's, and
            # another copy of the app may be allowed.
            self._notify_new = False
            self.notifyNewChanged.emit()

    def _set_hint(self, hint):
        if hint != self._notify_hint:
            self._notify_hint = hint
            self.notifyHintChanged.emit()

    @Property(str, notify=notifyHintChanged)
    def notifyHint(self):
        return self._notify_hint

    @Slot(int)
    def notify(self, count):
        def task():
            try:
                self._last_notification = platform.send_notification(count, self._last_notification)
            except Exception as exc:
                log.warning("couldn't show a notification: %s", type(exc).__name__)
        self._pool.start(task)
