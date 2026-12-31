"""How Gleaner behaves on a Mac. Most of it is checked on Linux too; what
needs the real system is marked mac_only."""
import subprocess
import sys
import tempfile
import threading
from urllib.error import URLError
from urllib.request import Request

import keyring.errors
import pytest

from gleaner import backend, desktop, instance, paths, secrets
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
def test_bad_certificates_are_refused():
    with pytest.raises(URLError, match="(?i)certificate"):
        backend.urlopen(Request("https://self-signed.badssl.com"), timeout=10)
