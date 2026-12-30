import threading
import time

import pytest
from PySide6.QtCore import QThread, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine

from fakes import OVERVIEW, FakeBackend, item
from gleaner import bridge as bridge_module
from gleaner.bridge import Backend
from gleaner.errors import FreshRSSError


@pytest.fixture
def fake():
    return FakeBackend()


@pytest.fixture
def bridge(fake, qapp):
    bridge = Backend(api=fake)
    yield bridge
    for gate in fake.gates.values():
        gate.set()
    bridge.shutdown()


class Log:
    """Every signal the bridge sends, in order."""
    def __init__(self, bridge):
        self.events = []
        self.threads = set()
        for name in ("configuredChanged", "overviewReady", "itemsReady", "itemStateChanged",
                     "operationFailed", "markedAllRead"):
            getattr(bridge, name).connect(lambda *args, name=name: self._add(name, args))

    def _add(self, name, args):
        self.events.append((name, *args))
        self.threads.add(QThread.currentThread())

    def named(self, name):
        return [e[1:] for e in self.events if e[0] == name]


@pytest.fixture
def log(bridge):
    return Log(bridge)


def idle(qtbot, bridge):
    qtbot.waitUntil(lambda: not bridge.busy, timeout=5000)


def load(qtbot, bridge, stream="feed/1"):
    bridge.loadItems(stream, True, "")
    idle(qtbot, bridge)


def test_connect_reports_configured_then_the_overview(qtbot, qapp):
    fake = FakeBackend(configured=False)
    bridge = Backend(api=fake)
    log = Log(bridge)
    assert bridge.configured is False
    bridge.connectServer("https://rss", "jason", "pw")
    idle(qtbot, bridge)
    assert log.events == [("configuredChanged", True), ("overviewReady", OVERVIEW)]
    assert bridge.configured is True
    assert log.threads == {qapp.thread()}
    bridge.shutdown()


def test_connect_failure_is_reported(qtbot, fake, bridge, log):
    fake.fail["connect"] = [FreshRSSError("not authorized")]
    bridge.connectServer("https://rss", "jason", "pw")
    idle(qtbot, bridge)
    assert log.events == [("operationFailed", "connect", "not authorized", "")]


def test_unexpected_errors_are_reported_without_their_details(qtbot, fake, bridge, log):
    fake.fail["connect"] = [ValueError("password was hunter2")]
    bridge.connectServer("https://rss", "jason", "hunter2")
    idle(qtbot, bridge)
    [(op, message, _)] = log.named("operationFailed")
    assert op == "connect" and "ValueError" in message and "hunter2" not in message


def test_refresh_and_load_items(qtbot, fake, bridge, log):
    bridge.refresh()
    bridge.loadItems("feed/1", False, "")
    idle(qtbot, bridge)
    assert log.named("overviewReady") == [(OVERVIEW,)]
    [(stream, page)] = log.named("itemsReady")
    assert stream == "feed/1" and [i["id"] for i in page["items"]] == ["a", "b"]
    assert fake.named("items") == [("feed/1", False, "")]


def test_edits_send_the_right_tags(qtbot, fake, bridge):
    bridge.setRead("a", True)
    bridge.setRead("a", False)
    bridge.setStarred("a", True)
    bridge.setStarred("a", False)
    idle(qtbot, bridge)
    assert fake.named("edit_tag") == [(("a",), fake.READ, ""), (("a",), "", fake.READ),
                                      (("a",), fake.STARRED, ""), (("a",), "", fake.STARRED)]


def test_a_failed_mark_rolls_back(qtbot, fake, bridge, log):
    load(qtbot, bridge)
    fake.fail["edit_tag"] = [FreshRSSError("could not reach server")]
    bridge.setRead("a", True)
    idle(qtbot, bridge)
    assert ("operationFailed", "mark", "could not reach server", "a") in log.events
    assert log.named("itemStateChanged") == [("a", {"read": False})]


def test_a_failed_star_rolls_back_to_starred(qtbot, fake, bridge, log):
    load(qtbot, bridge)
    fake.fail["edit_tag"] = [FreshRSSError("x")]
    bridge.setStarred("b", False)
    idle(qtbot, bridge)
    assert ("operationFailed", "star", "x", "b") in log.events
    assert log.named("itemStateChanged") == [("b", {"starred": True})]


def test_rollback_goes_to_what_the_server_has(qtbot, fake, bridge, log):
    load(qtbot, bridge)
    fake.fail["edit_tag"] = [FreshRSSError("x"), FreshRSSError("x")]
    bridge.setRead("a", True)
    bridge.setRead("a", False)
    idle(qtbot, bridge)
    assert log.named("itemStateChanged")[-1] == ("a", {"read": False})
    bridge.setRead("a", True)
    idle(qtbot, bridge)
    fake.fail["edit_tag"] = [FreshRSSError("x")]
    bridge.setRead("a", False)
    idle(qtbot, bridge)
    assert log.named("itemStateChanged")[-2:] == [("a", {"read": True}), ("a", {"read": True})]


def test_quick_toggles_reach_the_server_in_order(qtbot, fake, bridge):
    for n in range(40):
        bridge.setRead("a", n % 2 == 0)
    idle(qtbot, bridge)
    assert [add == fake.READ for _, add, _ in fake.named("edit_tag")] == [n % 2 == 0 for n in range(40)]


def test_mark_all_read_uses_the_time_the_list_was_loaded(qtbot, fake, bridge, log, monkeypatch):
    now = [1000.9]
    monkeypatch.setattr(bridge_module, "_now", lambda: now[0])
    load(qtbot, bridge)
    now[0] = 2000
    bridge.loadItems("feed/1", True, "c2")   # an older page doesn't move the time
    idle(qtbot, bridge)
    now[0] = 3000
    bridge.markAllRead("feed/1")
    idle(qtbot, bridge)
    assert fake.named("mark_all_read") == [("feed/1", 1000)]
    assert log.named("markedAllRead") == [("feed/1",)]
    assert len(log.named("overviewReady")) == 1   # counts are refreshed afterwards


def test_mark_all_read_on_an_unopened_feed_uses_the_overview_time(qtbot, fake, bridge, monkeypatch):
    now = [1000]
    monkeypatch.setattr(bridge_module, "_now", lambda: now[0])
    bridge.refresh()
    idle(qtbot, bridge)
    now[0] = 3000
    bridge.markAllRead("feed/9")
    idle(qtbot, bridge)
    assert fake.named("mark_all_read") == [("feed/9", 1000)]


def test_failed_mark_all_read(qtbot, fake, bridge, log):
    fake.fail["mark_all_read"] = [FreshRSSError("x")]
    bridge.markAllRead("feed/1")
    idle(qtbot, bridge)
    assert log.events == [("operationFailed", "mark-all", "x", "")]


def test_slots_return_at_once(qtbot, fake, bridge):
    for name in ("connect", "overview", "items", "edit_tag", "mark_all_read", "disconnect"):
        fake.gates[name] = threading.Event()
    calls = [lambda: bridge.refresh(), lambda: bridge.loadItems("feed/1", True, ""),
             lambda: bridge.setRead("a", True), lambda: bridge.setStarred("a", True),
             lambda: bridge.markAllRead("feed/1"), lambda: bridge.connectServer("u", "n", "p"),
             lambda: bridge.disconnectServer()]
    for call in calls:
        started = time.monotonic()
        call()
        assert time.monotonic() - started < 0.05
    assert bridge.busy


def test_only_the_newest_list_is_delivered(qtbot, fake, bridge, log):
    gate = fake.gates["items"] = threading.Event()
    bridge.loadItems("feed/1", True, "")
    qtbot.waitUntil(lambda: len(fake.named("items")) == 1)
    del fake.gates["items"]
    bridge.loadItems("feed/2", True, "")
    qtbot.waitUntil(lambda: len(log.named("itemsReady")) == 1)
    gate.set()
    idle(qtbot, bridge)
    assert [e[0] for e in log.named("itemsReady")] == ["feed/2"]


def test_results_from_before_a_disconnect_are_dropped(qtbot, fake, bridge, log):
    gate = fake.gates["overview"] = threading.Event()
    bridge.refresh()
    qtbot.waitUntil(lambda: len(fake.named("overview")) == 1)
    bridge.disconnectServer()
    qtbot.waitUntil(lambda: ("configuredChanged", False) in log.events)
    gate.set()
    idle(qtbot, bridge)
    assert log.events == [("configuredChanged", False)]


def test_disconnect_with_a_broken_keyring_still_disconnects(qtbot, fake, bridge, log):
    fake.fail["disconnect"] = [FreshRSSError("still in the system keyring")]
    bridge.disconnectServer()
    idle(qtbot, bridge)
    assert log.events == [("configuredChanged", False),
                          ("operationFailed", "disconnect", "still in the system keyring", "")]


def test_qml_can_call_it_and_read_the_results(qtbot, bridge):
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("backend", bridge)
    component = QQmlComponent(engine)
    component.setData(b"""
        import QtQml
        QtObject {
            property int total: -1
            property string feed: ""
            property string firstId: ""
            property double published: 0
            property var state: null
            property bool configured: backend.configured
            property bool sawBusy: false
            property var watcher: Connections {
                target: backend
                function onOverviewReady(o) { total = o.totalUnread; feed = o.categories[0].feeds[0].title }
                function onItemsReady(stream, page) { firstId = page.items[0].id; published = page.items[0].published }
                function onItemStateChanged(id, s) { state = s.read }
                function onBusyChanged() { if (backend.busy) sawBusy = true }
            }
            function go() { backend.refresh(); backend.loadItems("feed/1", true, ""); backend.setRead("a", true) }
        }""", QUrl())
    root = component.create()
    assert root, component.errorString()
    from PySide6.QtCore import QMetaObject
    QMetaObject.invokeMethod(root, "go")
    idle(qtbot, bridge)
    got = {n: root.property(n) for n in ("total", "feed", "firstId", "published", "state", "configured", "sawBusy")}
    assert got == {"total": 3, "feed": "One", "firstId": "a", "published": 1790000000, "state": True,
                   "configured": True, "sawBusy": True}
    root.deleteLater()


def test_edits_made_while_switching_servers_are_refused(qtbot, fake, bridge, log):
    load(qtbot, bridge)
    log.events.clear()
    gate = fake.gates["connect"] = threading.Event()
    bridge.connectServer("https://other", "jason", "pw")
    bridge.setRead("a", True)
    bridge.setStarred("b", False)
    bridge.markAllRead("feed/1")
    assert [e[0] for e in log.named("operationFailed")] == ["mark", "star", "mark-all"]
    assert log.named("itemStateChanged") == [("a", {"read": False}), ("b", {"starred": True})]
    gate.set()
    idle(qtbot, bridge)
    assert fake.named("edit_tag") == [] and fake.named("mark_all_read") == []
    bridge.setRead("a", True)
    idle(qtbot, bridge)
    assert len(fake.named("edit_tag")) == 1


def test_a_second_connect_while_one_is_running_is_ignored(qtbot, fake, bridge, log):
    gate = fake.gates["connect"] = threading.Event()
    bridge.connectServer("https://one", "jason", "pw")
    bridge.connectServer("https://two", "jason", "pw")
    gate.set()
    idle(qtbot, bridge)
    assert [c[0] for c in fake.named("connect")] == ["https://one"]
    assert log.named("configuredChanged") == [(True,)]
    assert fake.config["baseUrl"] == "https://one"


def test_connecting_again_after_a_disconnect_or_failure_works(qtbot, fake, bridge, log):
    fake.fail["connect"] = [FreshRSSError("x")]
    bridge.connectServer("https://one", "jason", "pw")
    idle(qtbot, bridge)
    bridge.disconnectServer()
    bridge.connectServer("https://two", "jason", "pw")
    idle(qtbot, bridge)
    assert log.named("configuredChanged") == [(False,), (True,)]
    assert bridge.configured and fake.config["baseUrl"] == "https://two"


def test_only_the_last_of_several_waiting_edits_reports_back(qtbot, fake, bridge, log):
    load(qtbot, bridge)
    gate = fake.gates["edit_tag"] = threading.Event()
    bridge.setRead("a", True)
    bridge.setRead("a", False)
    bridge.setStarred("a", True)
    gate.set()
    idle(qtbot, bridge)
    assert log.named("itemStateChanged") == [("a", {"read": False}), ("a", {"starred": True})]
