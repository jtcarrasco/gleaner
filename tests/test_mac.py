"""How Gleaner behaves on a Mac. Most of it is checked on Linux too; what
needs the real system is marked mac_only."""
import http.server
import os
import ssl
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
from urllib.error import URLError
from urllib.request import Request

import keyring.errors
import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest

from fakes import FakeBackend
from gleaner import app, backend, desktop, desktop_mac, instance, paths, secrets
from gleaner.errors import FreshRSSError

mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="needs a Mac")


# ------------------------------------------------------------ platform split

@mac_only
def test_the_app_needs_no_dbus():
    code = ("import sys; sys.modules.update(jeepney=None, secretstorage=None); "
            "import gleaner.desktop as d; assert d.platform.__name__ == 'gleaner.desktop_mac' and d.Desktop.mac")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


def test_main_thread_platforms_read_the_colors_directly(qtbot, monkeypatch):
    threads = []
    monkeypatch.setattr(desktop.platform, "ON_MAIN_THREAD", True)
    monkeypatch.setattr(desktop.platform, "read_appearance",
                        lambda: threads.append(threading.current_thread()) or ("dark", "#3366ff"))
    it = desktop.Desktop()
    it.refreshAppearance()
    qtbot.waitUntil(lambda: it.accent == "#3366ff")
    assert threads == [threading.main_thread()]


# ------------------------------------------------------------ login, files, network

@pytest.fixture
def mac(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "MAC", True)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    return tmp_path


def test_mac_folders(mac):
    folder = mac / "Library" / "Application Support" / "com.jtcarrasco.Gleaner"
    assert paths.config_dir() == paths.state_dir() == folder


def test_the_socket_path_is_short_enough(mac, monkeypatch):
    monkeypatch.setenv("HOME", "/Users/" + "x" * 40)
    monkeypatch.setattr(tempfile, "tempdir", "/var/folders/zz/zyxvpxvq6csfxvn_n0000000000000/T")
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/a/shell/setting/the/dock/does/not/have")
    path = instance.socket_path()
    assert str(path).startswith("/var/folders/") and len(str(path).encode()) <= 103


def test_only_the_keychain_is_used_on_a_mac(mac):
    from keyring.backends import macOS
    assert isinstance(secrets.real_keyring(), macOS.Keyring)


def test_keychain_messages(mac, monkeypatch):
    class Refused:
        def _fail(self, *args):
            raise keyring.errors.KeyringLocked("x")
        set_password = get_password = delete_password = _fail
    monkeypatch.setattr(secrets, "_keyring", Refused)
    for action, message in [
        (lambda: secrets.store_token("t"), "couldn't save the login: macOS didn't allow access to the Keychain. "
                                           "Connect again and choose Always Allow."),
        (secrets.load_token, "couldn't read the saved login from the Keychain. Unlock it or allow access, then refresh."),
        (secrets.clear_token, "the saved login is still in the Keychain, because macOS didn't allow access. "
                              "Connecting again will replace it.")]:
        with pytest.raises(FreshRSSError) as caught:
            action()
        assert str(caught.value) == message


def test_a_token_the_keychain_keeps_is_reported(mac, monkeypatch):
    """keyring's Mac backend raises the same error for "refused" as for "not there"."""
    class Keeps:
        def get_password(self, *args):
            return "still here"

        def delete_password(self, *args):
            raise keyring.errors.PasswordDeleteError("denied")
    monkeypatch.setattr(secrets, "_keyring", Keeps)
    with pytest.raises(FreshRSSError, match="still in the Keychain"):
        secrets.clear_token()


def test_disconnect_leaves_the_window_size(mac, monkeypatch):
    monkeypatch.setattr(secrets, "clear_token", lambda: None)
    for name in ("config.json", "window.json"):
        backend.save_json_atomic(paths.config_dir() / name, {})
    backend.disconnect()
    assert [f.name for f in paths.config_dir().iterdir()] == ["window.json"]


def test_linux_uses_no_extra_certificates(monkeypatch):
    monkeypatch.setattr(paths, "MAC", False)
    assert backend.tls_handlers() == []


@mac_only
def test_https_works():
    with backend.urlopen(Request("https://github.com"), timeout=10) as response:
        assert response.status == 200


@mac_only
def test_bad_certificates_are_refused(tmp_path):
    key, cert = tmp_path / "key.pem", tmp_path / "cert.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                    "-keyout", key, "-out", cert], check=True, capture_output=True)
    server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(URLError) as caught:
            backend.urlopen(Request(f"https://localhost:{server.server_port}"), timeout=10)
        assert isinstance(caught.value.reason, ssl.SSLCertVerificationError)
        assert "certificate" in backend._reason(caught.value) and "(" not in backend._reason(caught.value)
    finally:
        server.shutdown()
        server.server_close()


# ------------------------------------------------------------ colors, keys, wording

MAC_ACCENTS = ["#007aff", "#a550a7", "#f74f9e", "#ff5257", "#f7821b", "#ffc600", "#62ba46", "#8c8c8c"]


@pytest.mark.parametrize("scheme, name", [(Qt.ColorScheme.Dark, "dark"), (Qt.ColorScheme.Light, "light"),
                                          (Qt.ColorScheme.Unknown, "")])
def test_mac_colors(monkeypatch, scheme, name):
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Accent, QColor("#f7821b"))

    class App:
        styleHints = staticmethod(lambda: SimpleNamespace(colorScheme=lambda: scheme))
        palette = staticmethod(lambda: palette)
    monkeypatch.setattr(desktop_mac, "QGuiApplication", App)
    assert desktop_mac.read_appearance() == (name, "#f7821b")
    assert desktop_mac.ON_MAIN_THREAD is True


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("accent", MAC_ACCENTS)
def test_text_is_readable_with_every_mac_accent(window, scheme, accent):
    from test_desktop import contrast
    w = window()
    w.desktop.set(scheme, accent)
    accent, pane, on_accent = w.js("[String(Theme.accent), String(Theme.pane), String(Theme.accentText)]")
    assert contrast(accent, pane) >= 4.5 and contrast(on_accent, accent) >= 4.5


def test_tab_reaches_buttons(qapp):
    hints = qapp.styleHints()
    before = hints.tabFocusBehavior()
    hints.setTabFocusBehavior(Qt.TabFocusBehavior.TabFocusTextControls)
    try:
        app.mac_setup(qapp)
        assert hints.tabFocusBehavior() == Qt.TabFocusBehavior.TabFocusAllControls
    finally:
        hints.setTabFocusBehavior(before)


def command(w, key):
    # Qt calls the Mac's Command key "Control".
    QTest.keyClick(w.root, key, Qt.KeyboardModifier.ControlModifier)
    w.idle()


def test_mac_shortcuts(window, mac):
    w = window()
    command(w, Qt.Key.Key_Comma)
    assert w.reader.property("settingsOpen") is True
    command(w, Qt.Key.Key_W)
    assert w.root.property("visible") is False


def test_mac_shortcuts_stay_off_on_linux(window):
    w = window()
    command(w, Qt.Key.Key_Comma)
    command(w, Qt.Key.Key_W)
    assert w.reader.property("settingsOpen") is False and w.root.property("visible") is True


def key_names(w):
    return [k["key"] for k in w.find("keysHelp").property("keys").toVariant()]


def test_the_key_list_names_mac_keys(window, mac):
    names = key_names(window())
    assert {"Cmd+Q", "Cmd+,", "Cmd+W", "Return", "Fn+Left / Right", "Fn+Up / Down"} <= set(names)
    assert not {"Ctrl+Q", "Enter", "Home / End", "Page Up / Down"} & set(names)


def test_the_key_list_is_unchanged_on_linux(window):
    assert key_names(window()) == ["j / k", "h", "Home / End", "Enter", "Space", "Page Up / Down", "Esc", "r", "f", "m",
                                   "u", "n / p", "o", "q / R", ", / ?", "Ctrl+Q", "Right-click"]


@pytest.mark.parametrize("on_mac, words", [(True, "kept in your Mac's Keychain"), (False, "kept in your system keyring")])
def test_setup_names_where_the_login_is_kept(window, monkeypatch, on_mac, words):
    monkeypatch.setattr(paths, "MAC", on_mac)
    assert words in window(FakeBackend(configured=False)).find("tokenNote").property("text")


# ------------------------------------------------------------ notifications

class Center:
    """Stands in for UNUserNotificationCenter. status: 0 not asked or not
    answered, 1 refused, 2 allowed; answer None: the user ignores the prompt."""
    def __init__(self):
        self.answer, self.status, self.error, self.asked, self.sent = True, 0, None, 0, []

    def requestAuthorizationWithOptions_completionHandler_(self, options, done):
        self.asked += 1
        if self.answer is not None:
            self.status = 2 if self.answer else 1
            threading.Thread(target=done, args=(self.answer, self.error)).start()   # macOS answers on its own thread

    def getNotificationSettingsWithCompletionHandler_(self, done):
        settings = SimpleNamespace(authorizationStatus=lambda: self.status)
        threading.Thread(target=done, args=(settings,)).start()

    def addNotificationRequest_withCompletionHandler_(self, request, done):
        self.sent.append(request)
        done(self.error)


def ns_error(domain, code):
    return SimpleNamespace(domain=lambda: domain, code=lambda: code)


class Content:
    @classmethod
    def alloc(cls):
        return cls()

    def init(self):
        return self

    def setTitle_(self, title):
        self.title = title


@pytest.fixture
def center(mac, monkeypatch):
    center, bundle = Center(), SimpleNamespace(bundleIdentifier=lambda: paths.APP_ID)
    center.bundle = bundle
    monkeypatch.setitem(sys.modules, "Foundation", SimpleNamespace(NSBundle=SimpleNamespace(mainBundle=lambda: bundle)))
    monkeypatch.setitem(sys.modules, "UserNotifications", SimpleNamespace(
        UNUserNotificationCenter=SimpleNamespace(currentNotificationCenter=lambda: center),
        UNMutableNotificationContent=Content, UNAuthorizationOptionAlert=4,
        UNNotificationRequest=SimpleNamespace(
            requestWithIdentifier_content_trigger_=lambda name, content, trigger: (name, content.title))))
    monkeypatch.setattr(desktop, "platform", desktop_mac)
    return center


def test_permission_is_asked_for_only_when_turned_on(qtbot, center):
    it = desktop.Desktop()
    it.refreshAppearance()
    qtbot.wait(50)
    assert center.asked == 0
    it.notifyNew = True
    qtbot.wait(50)
    assert center.asked == 1 and it.notifyNew is True and it.notifyHint == ""
    center.status = 0                      # macOS forgot the answer
    again = desktop.Desktop()              # saved as on
    again.refreshAppearance()
    qtbot.waitUntil(lambda: again.notifyHint == desktop_mac.WAITING)
    assert center.asked == 1 and again.notifyNew is True


def test_an_ignored_prompt_is_explained_and_asked_once(qtbot, center):
    center.answer = None
    it = desktop.Desktop()
    it.notifyNew = True
    assert it.notifyHint == desktop_mac.WAITING
    for _ in range(3):
        it.refreshAppearance()
        qtbot.wait(20)
    assert center.asked == 1 and it.notifyNew is True and it.notifyHint == desktop_mac.WAITING
    center.status = 2                      # allowed after all
    it.refreshAppearance()
    qtbot.waitUntil(lambda: it.notifyHint == "")


@pytest.mark.parametrize("error, hint", [
    (None, "Notifications are off for Gleaner in System Settings."),
    (ns_error("UNErrorDomain", 1), "Notifications are off for Gleaner in System Settings."),
    (ns_error("Other", 7), "macOS couldn't turn on notifications for Gleaner.")])
def test_refused_permission_turns_the_switch_off_and_says_why(qtbot, center, error, hint):
    center.answer, center.error = False, error
    it = desktop.Desktop()
    it.notifyNew = True
    qtbot.waitUntil(lambda: it.notifyNew is False)
    assert it.notifyHint == hint
    center.answer, center.error = True, None
    it.notifyNew = True
    qtbot.wait(50)
    assert it.notifyNew is True and it.notifyHint == ""


def test_permission_taken_back_later_is_noticed(qtbot, center):
    it = desktop.Desktop()
    it.notifyNew = True
    qtbot.wait(50)
    center.status = 1
    it.refreshAppearance()    # what coming back to the window does
    qtbot.waitUntil(lambda: it.notifyNew is False)
    assert it.notifyHint == "Notifications are off for Gleaner in System Settings."


def test_a_failed_notification_is_logged(qtbot, center, caplog):
    center.error = ns_error("UNErrorDomain", 1)
    desktop.Desktop().notify(1)
    qtbot.waitUntil(lambda: "UNErrorDomain 1" in caplog.text)


def test_mac_notifications_replace_each_other(qtbot, center):
    it = desktop.Desktop()
    it.notify(1)
    it.notify(3)
    qtbot.waitUntil(lambda: len(center.sent) == 2)
    assert center.sent == [("new-articles", "1 new article"), ("new-articles", "3 new articles")]


def test_nothing_is_sent_outside_the_app_bundle(qtbot, center):
    """From source the process is Python's, and macOS would end it for asking."""
    center.bundle.bundleIdentifier = lambda: "org.python.python"
    it = desktop.Desktop()
    it.notify(1)
    it.notifyNew = True
    qtbot.waitUntil(lambda: it.notifyNew is False)
    assert center.sent == [] and center.asked == 0
    assert it.notifyHint == "Notifications only work in the installed app."
    # The installed app shares the settings, and there it does work.
    assert desktop.Desktop().notifyNew is True


def test_setup_shows_the_hint(window):
    w = window()
    w.reader.setProperty("settingsOpen", True)
    assert not w.shown("notifyHint")
    w.desktop._set_hint("Notifications are off for Gleaner in System Settings.")
    w.idle()
    assert w.shown("notifyHint")


# ------------------------------------------------------------ Keychain prompts

class CountingKeychain:
    def __init__(self, token="tok"):
        self.token, self.reads = token, 0

    def get_password(self, *args):
        self.reads += 1
        if self.token is None:
            raise keyring.errors.KeyringLocked("denied")
        return self.token

    def set_password(self, service, account, value):
        self.token = value

    def delete_password(self, *args):
        self.token = ""


@pytest.fixture
def keychain(mac, monkeypatch):
    keychain = CountingKeychain()
    monkeypatch.setattr(secrets, "_keyring", lambda: keychain)
    backend.save_json_atomic(paths.config_dir() / "config.json", {"baseUrl": "https://rss", "username": "jason"})
    return keychain


def test_the_keychain_is_read_once(keychain):
    for _ in range(3):
        assert backend.load_session() == ("https://rss", "tok")
    assert keychain.reads == 1
    secrets.store_token("new")
    assert backend.load_session() == ("https://rss", "new")
    secrets.clear_token()
    with pytest.raises(FreshRSSError, match="not connected"):
        backend.load_session()


def test_a_refusal_is_not_asked_again_until_the_user_refreshes(keychain):
    keychain.token = None
    for _ in range(3):
        with pytest.raises(FreshRSSError, match="Keychain"):
            backend.load_session()
    assert keychain.reads == 1
    keychain.token = "tok"
    backend.retry_login()
    assert backend.load_session() == ("https://rss", "tok")


def test_linux_reads_the_keyring_every_time(keychain, monkeypatch):
    monkeypatch.setattr(paths, "MAC", False)
    for _ in range(3):
        secrets.load_token()
    assert keychain.reads == 3


def test_refresh_retries_the_login_but_the_timer_does_not(window):
    w = window()
    w.bridge.refresh()     # the timer
    w.idle()
    assert w.fake.named("retry_login") == []
    w.reader.refresh()
    w.idle()
    assert w.fake.named("retry_login") == [()]


def test_the_timer_waits_for_an_open_prompt(window, monkeypatch):
    for on_mac, refreshes in ((True, 1), (False, 2)):
        monkeypatch.setattr(paths, "MAC", on_mac)
        w = window()
        w.fake.calls.clear()
        gate = w.fake.gates["overview"] = threading.Event()
        w.bridge.refresh()
        w.js("reader.timedRefresh()")
        gate.set()
        w.idle()
        assert len(w.fake.named("overview")) == refreshes


def test_quitting_does_not_wait_for_a_prompt(tmp_path):
    code = """
import time
from PySide6.QtCore import QTimer
from gleaner import app, backend, paths, secrets
paths.MAC = True
class Blocked:
    def get_password(self, *args):
        print("asked", flush=True)
        time.sleep(30)
secrets._keyring = Blocked
backend.save_json_atomic(paths.config_dir() / "config.json", {"baseUrl": "http://127.0.0.1:9", "username": "x"})
class Quick(app.QGuiApplication):
    def exec(self):
        QTimer.singleShot(1000, self.quit)
        return super().exec()
app.QGuiApplication = Quick
raise SystemExit(app.main())
"""
    env = {**os.environ, "HOME": str(tmp_path), "TMPDIR": str(tmp_path), "QT_QPA_PLATFORM": "offscreen",
           "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=9)
    assert result.returncode == 0 and result.stdout == "asked\n", result.stderr
    assert (tmp_path / "Library/Application Support/com.jtcarrasco.Gleaner/window.json").exists()


# ------------------------------------------------------------ window position

SCREEN = QRect(0, 25, 1470, 900)
SECOND = QRect(-1920, 0, 1920, 1080)


@pytest.mark.parametrize("position, screens, kept", [
    ((40, 60), [SCREEN], True),
    ((1300, 800), [SCREEN], True),           # partly outside, but easy to grab
    ((-1500, 200), [SCREEN, SECOND], True),
    ((-1500, 200), [SCREEN], False),         # that display is gone
    ((1440, 200), [SCREEN], False),          # only a sliver left
    ((40, 2000), [SCREEN], False),
    ((40, -300), [SCREEN], False),           # the title bar is out of reach
])
def test_a_position_is_used_only_where_the_title_bar_shows(monkeypatch, position, screens, kept):
    monkeypatch.setattr(paths, "MAC", True)
    app.save_window(1100, 700, False, position)
    saved = app.load_window(screens)
    assert (saved.get("x"), saved.get("y")) == (position if kept else (None, None))
    assert (saved["width"], saved["height"]) == (1100, 700)


@pytest.mark.parametrize("position", ['"x": 40', '"x": "left", "y": 60', '"x": true, "y": 60', '"x": 1e99, "y": 60',
                                      '"x": 99999999999999, "y": 60'])
def test_a_damaged_position_keeps_the_size(monkeypatch, position):
    monkeypatch.setattr(paths, "MAC", True)
    path = paths.state_dir() / "window.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"width": 1100, "height": 700, %s}' % position)
    assert app.load_window([SCREEN]) == {"width": 1100, "height": 700, "maximized": False}


def test_the_window_reopens_where_it_was(tmp_path):
    code = """
import sys
from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from gleaner import app, paths
paths.MAC = True
class Quick(QGuiApplication):
    def exec(self):
        window = self.topLevelWindows()[0]
        print(window.x(), window.y(), flush=True)
        if len(sys.argv) > 1:
            window.setPosition(int(sys.argv[1]), int(sys.argv[2]))
        QTimer.singleShot(200, self.quit)
        return super().exec()
app.QGuiApplication = Quick
raise SystemExit(app.main())
"""
    env = {**os.environ, "HOME": str(tmp_path), "QT_QPA_PLATFORM": "offscreen",
           "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}

    def launch(*move):
        with tempfile.TemporaryDirectory(dir="/tmp") as folder:   # short enough for a socket
            result = subprocess.run([sys.executable, "-c", code, *move], capture_output=True, text=True, timeout=9,
                                    env={**env, "TMPDIR": folder})
        assert result.returncode == 0, result.stderr
        return result.stdout.split()
    launch("123", "145")
    assert launch() == ["123", "145"]
    assert launch() == ["123", "145"]   # and it doesn't creep
