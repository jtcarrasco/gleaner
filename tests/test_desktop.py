import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from gleaner import app, desktop, desktop_linux, paths
from gleaner.instance import SingleInstance


@pytest.fixture(autouse=True)
def runtime(monkeypatch):
    # Not tmp_path: on a Mac that is already too long for a socket.
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        monkeypatch.setenv("XDG_RUNTIME_DIR", folder)
        monkeypatch.setenv("TMPDIR", folder)   # what a Mac uses instead
        monkeypatch.delenv("FLATPAK_ID", raising=False)
        yield Path(folder)


# ------------------------------------------------------------ appearance

@pytest.mark.parametrize("replies, expected", [
    ({"color-scheme": ("v", ("u", 1)), "accent-color": ("v", ("(ddd)", (0.2, 0.4, 1.0)))}, ("dark", "#3366ff")),
    ({"color-scheme": ("u", 2), "accent-color": ("(ddd)", (1.0, 0.0, 0.0))}, ("light", "#ff0000")),
    ({"color-scheme": ("u", 0)}, ("", "")),
    ({"accent-color": ("(ddd)", (-1.0, -1.0, -1.0))}, ("", "")),       # "no accent"
    ({"accent-color": ("s", "purple"), "color-scheme": ("s", "x")}, ("", "")),
    ({}, ("", "")),
])
def test_reading_the_portal(monkeypatch, replies, expected):
    def call(address, method, signature, args):
        if args[1] not in replies:
            raise RuntimeError("Requested setting not found")
        return (replies[args[1]],)
    monkeypatch.setattr(desktop_linux, "_call", call)
    assert desktop_linux.read_appearance() == expected


def test_appearance_reaches_qml_without_blocking(qtbot, monkeypatch):
    def slow():
        time.sleep(0.3)
        return "dark", "#3366ff"
    monkeypatch.setattr(desktop.platform, "read_appearance", slow)
    monkeypatch.setattr(desktop.platform, "ON_MAIN_THREAD", False)
    it = desktop.Desktop()
    started = time.monotonic()
    it.refreshAppearance()
    assert time.monotonic() - started < 0.05
    qtbot.waitUntil(lambda: it.scheme == "dark" and it.accent == "#3366ff")


# ------------------------------------------------------------ theme

def luminance(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    parts = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a, b):
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("accent", ["", "#ffff00", "#000080", "#ffffff", "#000000", "#e01b24", "#808080", "#3584e4"])
def test_contrast_with_any_accent(window, scheme, accent):
    w = window()
    w.desktop.set(scheme, accent)
    assert w.js("Theme.dark") is (scheme == "dark")
    color = lambda name: w.js(f"String(Theme.{name})")  # noqa: E731
    on_selected = w.js("String(Qt.tint(Theme.pane, Theme.selected))")
    pairs = [(color(fg), color(bg)) for fg in ("text", "muted", "danger", "accent") for bg in ("window", "pane")]
    pairs += [(color("accentText"), color("accent")), (color("text"), on_selected)]
    assert [(p, round(contrast(*p), 2)) for p in pairs if contrast(*p) < 4.5] == []


def test_the_theme_follows_the_desktop_while_running(window):
    w = window()
    w.desktop.set("dark", "")
    assert w.js("Theme.dark") is True
    w.desktop.set("light", "")
    assert w.js("Theme.dark") is False


# ------------------------------------------------------------ title

def test_the_title_shows_the_unread_count(window):
    w = window()
    assert w.root.property("title") == "3 unread · Gleaner"
    w.reader.openArticle(0)
    assert w.root.property("title") == "2 unread · Gleaner"
    w.bridge.disconnectServer()
    w.idle()
    assert w.root.property("title") == "Gleaner"


# ------------------------------------------------------------ notifications

def more_unread(monkeypatch, total):
    import fakes
    monkeypatch.setattr(fakes, "OVERVIEW", {**fakes.OVERVIEW, "totalUnread": total})


def test_notifications_are_off_by_default_and_remembered(window):
    w = window()
    assert desktop.Desktop().notifyNew is False
    it = desktop.Desktop()
    it.notifyNew = True
    assert desktop.Desktop().notifyNew is True
    assert json.loads((paths.config_dir() / "settings.json").read_text()) == {"notifyNew": True}
    assert w.find("notifySwitch").property("checked") is False


def test_new_articles_notify_only_when_asked_and_in_the_background(window, monkeypatch):
    w = window()
    w.reader.setProperty("windowActive", False)
    more_unread(monkeypatch, 5)
    w.bridge.refresh()
    w.idle()
    assert w.desktop.sent == []                  # off
    w.desktop.notifyNew = True
    w.bridge.refresh()
    w.idle()
    assert w.desktop.sent == []                  # nothing new
    more_unread(monkeypatch, 9)
    w.bridge.refresh()
    w.idle()
    assert w.desktop.sent == [4]
    more_unread(monkeypatch, 2)                  # read somewhere else
    w.bridge.refresh()
    w.idle()
    w.reader.setProperty("windowActive", True)
    more_unread(monkeypatch, 20)
    w.bridge.refresh()
    w.idle()
    assert w.desktop.sent == [4]


def test_the_notification_text(monkeypatch):
    calls = []
    monkeypatch.setattr(desktop_linux, "_call", lambda address, method, signature, args: calls.append((method, args)) or (7,))
    first = desktop_linux.send_notification(1, 0)
    desktop_linux.send_notification(3, first)
    assert [c[0] for c in calls] == ["Notify", "Notify"]
    assert calls[0][1][3:5] == ("Gleaner", "1 new article") and calls[1][1][4] == "3 new articles"
    assert calls[1][1][1] == 7   # replaces the first one


def test_the_notification_is_a_valid_dbus_message(monkeypatch):
    from jeepney import new_method_call
    sent = []
    monkeypatch.setattr(desktop_linux, "_call", lambda *args: sent.append(new_method_call(*args).serialise(1)) or (1,))
    desktop_linux.send_notification(2, 0)
    assert b"2 new articles" in sent[0]


def test_the_dbus_connection_stays_open(monkeypatch):
    """GNOME takes a notification down when the app that sent it disconnects."""
    opened = []

    class Connection:
        closed = broken = False

        def send_and_get_reply(self, message, timeout):
            if self.broken:
                raise ConnectionResetError
            return message

        def close(self):
            self.closed = True

    monkeypatch.setattr(desktop_linux, "_connection", None)
    monkeypatch.setattr(desktop_linux, "open_dbus_connection", lambda bus: opened.append(Connection()) or opened[-1])
    monkeypatch.setattr(desktop_linux, "unwrap_msg", lambda message: (1,))
    desktop_linux.send_notification(1, 0)
    desktop_linux.send_notification(2, 1)
    assert [c.closed for c in opened] == [False]
    opened[0].broken = True
    with pytest.raises(ConnectionResetError):
        desktop_linux.send_notification(3, 1)
    desktop_linux.send_notification(3, 1)   # a lost connection is replaced
    assert [c.closed for c in opened] == [True, False]


def test_a_desktop_without_notifications_is_fine(qtbot, monkeypatch):
    def fail(*args):
        raise RuntimeError("no service")
    monkeypatch.setattr(desktop_linux, "_call", fail)
    it = desktop.Desktop()
    it.notify(3)
    it.refreshAppearance()
    qtbot.wait(100)
    assert (it.scheme, it.accent) == ("", "")


# ------------------------------------------------------------ window size

def test_window_size_is_remembered():
    assert app.load_window() == {}
    app.save_window(1100, 700, False, (0, 0))
    assert app.load_window() == {"width": 1100, "height": 700, "maximized": False}


@pytest.mark.parametrize("content", ["", "[]", '{"width": "wide"}', '{"width": 5, "height": 700}',
                                     '{"width": 1e9, "height": 700}', '{"width": true, "height": true}'])
def test_a_damaged_window_file_is_ignored(content):
    path = paths.state_dir() / "window.json"
    path.parent.mkdir(parents=True)
    path.write_text(content)
    assert app.load_window() == {}


def test_linux_leaves_the_position_to_the_window_manager():
    app.save_window(1100, 700, False, (40, 60))
    assert app.load_window() == {"width": 1100, "height": 700, "maximized": False}


# ------------------------------------------------------------ single instance

def test_the_socket_is_shared_inside_a_flatpak(runtime, monkeypatch):
    from gleaner.instance import socket_path
    assert socket_path() == runtime / "com.jtcarrasco.Gleaner.sock"
    monkeypatch.setenv("FLATPAK_ID", paths.APP_ID)
    assert socket_path() == runtime / "app" / paths.APP_ID / "com.jtcarrasco.Gleaner.sock"


def test_a_second_instance_hands_over(qtbot):
    first, second = SingleInstance(), SingleInstance()
    tokens = []
    first.activated.connect(tokens.append)
    assert first.claim("") is True
    assert second.claim("token-1") is False
    qtbot.waitUntil(lambda: tokens == ["token-1"])
    first.close()
    assert second.claim("") is True
    second.close()


def test_a_socket_left_by_a_crash_does_not_block(runtime, qtbot):
    import socket
    left = socket.socket(socket.AF_UNIX)
    left.bind(str(runtime / "com.jtcarrasco.Gleaner.sock"))
    left.close()
    it = SingleInstance()
    assert it.claim("") is True
    it.close()


def test_launching_twice_for_real(runtime):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}
    first = subprocess.Popen([sys.executable, "-m", "gleaner"], env=env, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.monotonic() + 10
        while not (runtime / "com.jtcarrasco.Gleaner.sock").exists():
            assert first.poll() is None and time.monotonic() < deadline
            time.sleep(0.05)
        second = subprocess.run([sys.executable, "-m", "gleaner"], env=env, capture_output=True, text=True, timeout=10)
        assert second.returncode == 0 and second.stderr == ""
        assert first.poll() is None
    finally:
        first.terminate()
        errors = first.communicate(timeout=10)[1]
    assert not re.search("Error|Traceback|qml", errors), errors


def test_a_second_launch_brings_the_window_back(window):
    w = window()
    w.root.showMinimized()
    app.raise_window(w.root, "")
    assert w.root.property("visible") and not (w.root.windowStates() & w.root.windowState().WindowMinimized)


def test_a_theme_change_while_reading_is_noticed(window):
    w = window()
    before = w.desktop.refreshes
    QGuiApplication.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Dark)
    assert w.desktop.refreshes == before + 1
