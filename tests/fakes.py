"""A stand-in for gleaner.backend with scripted results and failures."""
import threading

from gleaner.backend import READ, READING_LIST, STARRED  # noqa: F401
from gleaner.errors import FreshRSSError

OVERVIEW = {"totalUnread": 3, "categories": [
    {"id": "user/-/label/Tech", "label": "Tech", "unread": 3, "feeds": [
        {"id": "feed/1", "title": "One", "unread": 3, "iconUrl": "", "htmlUrl": ""}]}]}


def item(id, read=False, starred=False):
    return {"id": id, "title": id, "published": 1790000000, "author": "", "url": "", "feedId": "feed/1",
            "feedTitle": "One", "read": read, "starred": starred, "summary": "", "thumbnail": ""}


class FakeBackend:
    READ, STARRED, READING_LIST = READ, STARRED, READING_LIST

    def __init__(self, configured=True):
        self.config = {"baseUrl": "https://rss", "username": "jason"} if configured else {}
        self.calls = []
        self.fail = {}      # function name -> exceptions, one per call (None = succeed)
        self.gates = {}     # function name -> Event the call waits for
        self.pages = {}     # stream id -> page
        self.lock = threading.Lock()

    def _call(self, name, *args):
        with self.lock:
            self.calls.append((name, *args))
            errors = self.fail.get(name)
            error = errors.pop(0) if errors else None
        gate = self.gates.get(name)
        if gate:
            gate.wait(5)
        if error:
            raise error

    def named(self, name):
        with self.lock:
            return [c[1:] for c in self.calls if c[0] == name]

    def load_config(self):
        return self.config

    def load_session(self):
        if not self.config:
            raise FreshRSSError("not connected")
        return "https://rss", "tok"

    def retry_login(self):
        self._call("retry_login")

    def connect(self, url, user, password):
        self._call("connect", url, user, password)
        self.config = {"baseUrl": url, "username": user}
        return OVERVIEW

    def disconnect(self):
        self.config = {}
        self._call("disconnect")

    def overview(self, base_url, token):
        self._call("overview")
        return OVERVIEW

    def items(self, base_url, token, stream, *, unread_only=True, continuation=""):
        self._call("items", stream, unread_only, continuation)
        return self.pages.get(stream, {"items": [item("a"), item("b", starred=True)], "continuation": "c2"})

    def edit_tag(self, base_url, token, ids, *, add="", remove=""):
        self._call("edit_tag", tuple(ids), add, remove)

    def mark_all_read(self, base_url, token, stream, before_ts=0):
        self._call("mark_all_read", stream, before_ts)
