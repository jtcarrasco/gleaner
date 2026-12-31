"""The object QML talks to. Slots return at once; the blocking backend calls
run on worker threads and their results come back as signals, always on the
main thread."""
import logging
import time
from collections import Counter

from PySide6.QtCore import Property, QObject, Qt, QThreadPool, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from gleaner import backend as default_api
from gleaner.backend import is_web_url
from gleaner.errors import FreshRSSError

SWITCHING_MESSAGE = "still changing the connection, try again in a moment"

log = logging.getLogger(__name__)


def _now() -> float:
    return time.time()


class Backend(QObject):
    configuredChanged = Signal(bool)
    busyChanged = Signal()
    overviewReady = Signal("QVariantMap")
    itemsReady = Signal(str, "QVariantMap")            # stream, page
    itemStateChanged = Signal(str, "QVariantMap")      # item id, {"read"/"starred": what the server has}
    markedAllRead = Signal(str)                        # stream
    operationFailed = Signal(str, str, str)            # operation, message, item id or ""

    _finished = Signal(object)

    def __init__(self, parent=None, api=default_api):
        super().__init__(parent)
        self._api = api
        self._configured = bool(api.load_config())
        self._pending = Counter()  # operations under way, by name
        # Loads run in parallel. Edits run one at a time, in order, so quick
        # toggles on one item can't reach the server the wrong way round.
        self._loads = QThreadPool.globalInstance()
        self._edits = QThreadPool(self)
        self._edits.setMaxThreadCount(1)
        self._session = 0         # results from an older session are dropped
        self._list = 0            # so are pages of a list that was replaced
        self._forget()
        self._finished.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def _forget(self):
        self._waiting = Counter()  # (item id, field) -> edits not answered yet
        self._item_state = {}     # item id -> {"read", "starred"} as the server has it
        self._loaded_at = {}      # stream -> when its first page was requested
        self._overview_at = 0

    # ------------------------------------------------------------ plumbing

    def _run(self, pool, op, work, done, *, item_id="", failed=None, current=None):
        """Run work() on the pool, then done(result) or failed() on the main
        thread. Nothing is reported once current() is false."""
        session = self._session

        def is_current():
            return session == self._session and (current is None or current())

        def finish(result, error):
            self._pending[op] -= 1
            if not is_current():
                return
            if error is None:
                done(result)
                return
            if failed:
                failed()
            self.operationFailed.emit(op, error, item_id)

        def task():
            result, error = None, None
            try:
                result = work()
            except FreshRSSError as exc:
                error = str(exc)
            except Exception as exc:
                # No details: they could hold the password or token.
                log.error("%s failed: %s", op, type(exc).__name__)
                error = f"something went wrong ({type(exc).__name__})"
            try:
                self._finished.emit(lambda: finish(result, error))
            except RuntimeError:
                pass  # the app is closing and this object is gone

        self._pending[op] += 1
        if self._pending.total() == 1:
            self.busyChanged.emit()
        pool.start(task)

    @Slot(object)
    def _deliver(self, finish):
        try:
            finish()
        finally:
            if not self.busy:
                self.busyChanged.emit()

    def shutdown(self, timeout_ms: int = 5000):
        """Give edits already made a moment to reach the server before quitting."""
        self._edits.waitForDone(timeout_ms)

    # ------------------------------------------------------------ state

    @Property(bool, notify=configuredChanged)
    def configured(self):
        return self._configured

    @Property(bool, notify=busyChanged)
    def busy(self):
        return self._pending.total() > 0

    @Property(str, notify=configuredChanged)
    def serverUrl(self):
        return self._api.load_config().get("baseUrl", "")

    @Property(str, notify=configuredChanged)
    def username(self):
        return self._api.load_config().get("username", "")

    def _switching(self):
        return self._pending["connect"] > 0 or self._pending["disconnect"] > 0

    def _set_configured(self, value):
        self._configured = value
        self.configuredChanged.emit(value)

    # ------------------------------------------------------------ connection

    @Slot(str, str, str)
    def connectServer(self, url, user, password):
        if self._pending["connect"]:
            return  # the first attempt reports how it went
        requested = _now()

        def done(overview):
            self._session += 1
            self._forget()
            self._overview_at = requested
            self._set_configured(True)
            self.overviewReady.emit(overview)

        self._run(self._edits, "connect", lambda: self._api.connect(url, user, password), done)

    @Slot()
    def disconnectServer(self):
        self._session += 1
        self._forget()

        still_configured = False

        def work():
            nonlocal still_configured
            try:
                self._api.disconnect()
            finally:  # read here: a connect queued behind this one may save a new login
                still_configured = bool(self._api.load_config())

        def disconnected(_=None):
            self._set_configured(still_configured)

        self._run(self._edits, "disconnect", work, disconnected, failed=disconnected)

    # ------------------------------------------------------------ loading

    @Slot()
    def retryLogin(self):
        self._api.retry_login()

    @Slot()
    def refresh(self):
        requested = _now()

        def done(overview):
            self._overview_at = requested
            self.overviewReady.emit(overview)

        self._run(self._loads, "refresh", lambda: self._api.overview(*self._api.load_session()), done)

    @Slot(str, bool, str)
    def loadItems(self, stream, unreadOnly, continuation):
        requested = _now()
        if not continuation:
            self._list += 1
        wanted = self._list

        def work():
            return self._api.items(*self._api.load_session(), stream,
                                   unread_only=unreadOnly, continuation=continuation)

        def done(page):
            if not continuation:
                self._loaded_at[stream] = requested
            for item in page["items"]:
                self._item_state[item["id"]] = {"read": item["read"], "starred": item["starred"]}
            self.itemsReady.emit(stream, page)

        self._run(self._loads, "items", work, done, current=lambda: wanted == self._list)

    # ------------------------------------------------------------ editing

    @Slot(str, bool)
    def setRead(self, id, read):
        self._edit("mark", id, "read", read, self._api.READ)

    @Slot(str, bool)
    def setStarred(self, id, starred):
        self._edit("star", id, "starred", starred, self._api.STARRED)

    def _edit(self, op, item_id, key, value, tag):
        def work():
            self._api.edit_tag(*self._api.load_session(), [item_id], **{"add" if value else "remove": tag})

        def answered():
            self._waiting[item_id, key] -= 1
            if self._waiting[item_id, key] <= 0:  # else a newer edit will report
                del self._waiting[item_id, key]
                report()

        def report():
            state = self._item_state.setdefault(item_id, {"read": False, "starred": False})
            self.itemStateChanged.emit(item_id, {key: state[key]})

        def done(_):
            self._item_state.setdefault(item_id, {"read": False, "starred": False})[key] = value
            answered()

        # Queued behind a connect, the edit would go to the new server.
        if self._switching():
            report()
            self.operationFailed.emit(op, SWITCHING_MESSAGE, item_id)
            return
        self._waiting[item_id, key] += 1
        self._run(self._edits, op, work, done, item_id=item_id, failed=answered)

    @Slot(str)
    def markAllRead(self, stream):
        if self._switching():
            self.operationFailed.emit("mark-all", SWITCHING_MESSAGE, "")
            return
        # Up to when the user last saw the list, so newer items stay unread.
        before = int(self._loaded_at.get(stream) or self._overview_at or _now())

        def work():
            self._api.mark_all_read(*self._api.load_session(), stream, before)

        def done(_):
            self.markedAllRead.emit(stream)
            self.refresh()

        self._run(self._edits, "mark-all", work, done)

    # ------------------------------------------------------------ desktop

    @Slot(str)
    def openLink(self, url):
        """The only way a link leaves the app. Feeds are untrusted, so nothing
        but web addresses reaches the desktop's URL handlers."""
        if is_web_url(url):
            QDesktopServices.openUrl(QUrl(url))
