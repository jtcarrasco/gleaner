import json

import keyring.errors
import pytest

from gleaner import backend, paths, secrets


class MemoryKeyring:
    def __init__(self):
        self.data = {}

    def set_password(self, service, account, value):
        self.data[(service, account)] = value

    def get_password(self, service, account):
        return self.data.get((service, account))

    def delete_password(self, service, account):
        if (service, account) not in self.data:
            raise keyring.errors.PasswordDeleteError("not found")
        del self.data[(service, account)]


class BrokenKeyring:
    def __init__(self, error):
        self.error = error

    def _fail(self, *args):
        raise self.error

    set_password = get_password = delete_password = _fail


@pytest.fixture(autouse=True)
def dirs(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


@pytest.fixture
def ring(monkeypatch):
    ring = MemoryKeyring()
    monkeypatch.setattr(secrets, "_keyring", lambda: ring)
    return ring


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(backend, "check_is_freshrss", lambda url: None)
    monkeypatch.setattr(backend, "login", lambda url, user, password: "jason/s3cret")
    monkeypatch.setattr(backend, "overview", lambda url, token: {"totalUnread": 7, "categories": []})


def test_dirs_follow_xdg_and_ignore_relative_paths(tmp_path, monkeypatch):
    assert paths.config_dir() == tmp_path / "config" / "com.jtcarrasco.Gleaner"
    assert paths.state_dir() == tmp_path / "state" / "com.jtcarrasco.Gleaner"
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative")
    assert paths.config_dir() == tmp_path / ".config" / "com.jtcarrasco.Gleaner"


def test_token_round_trip(ring):
    assert secrets.load_token() is None
    secrets.store_token("tok")
    assert secrets.load_token() == "tok"
    secrets.clear_token()
    assert secrets.load_token() is None
    secrets.clear_token()  # nothing stored: still fine


KEYRING_ERRORS = [keyring.errors.NoKeyringError("x"), keyring.errors.InitError("x"),
                  keyring.errors.KeyringLocked("x"), RuntimeError("no D-Bus session")]


@pytest.mark.parametrize("error", KEYRING_ERRORS, ids=lambda e: type(e).__name__)
def test_no_keyring_gives_a_plain_message(monkeypatch, error):
    monkeypatch.setattr(secrets, "_keyring", lambda: BrokenKeyring(error))
    with pytest.raises(backend.FreshRSSError) as caught:
        secrets.store_token("tok")
    assert str(caught.value) == backend.NO_KEYRING_MESSAGE
    with pytest.raises(backend.FreshRSSError, match="couldn't read the saved login"):
        secrets.load_token()


def test_only_the_secret_service_is_ever_used():
    from keyring.backends import SecretService
    assert isinstance(secrets.real_keyring(), SecretService.Keyring)


def test_connect_saves_the_address_and_keeps_the_token_out_of_files(ring, server, tmp_path):
    result = backend.connect("rss.example.com/", "jason", "apipw")
    assert result["totalUnread"] == 7
    path = paths.config_dir() / "config.json"
    assert json.loads(path.read_text()) == {"baseUrl": "https://rss.example.com", "username": "jason"}
    assert secrets.load_token() == "jason/s3cret"
    assert backend.load_session() == ("https://rss.example.com", "jason/s3cret")
    for f in tmp_path.rglob("*"):
        if f.is_file():
            assert "s3cret" not in f.read_text() and "apipw" not in f.read_text()


def test_connect_without_a_keyring_saves_nothing(server, monkeypatch):
    monkeypatch.setattr(secrets, "_keyring", lambda: BrokenKeyring(keyring.errors.NoKeyringError()))
    with pytest.raises(backend.FreshRSSError, match="no system keyring"):
        backend.connect("rss.example.com", "jason", "apipw")
    assert backend.load_config() == {}


def test_connect_saves_nothing_when_the_first_load_fails(ring, server, monkeypatch):
    def fail(url, token):
        raise backend.FreshRSSError("request failed: HTTP 500")
    monkeypatch.setattr(backend, "overview", fail)
    with pytest.raises(backend.FreshRSSError):
        backend.connect("rss.example.com", "jason", "apipw")
    assert backend.load_config() == {} and ring.data == {}


def test_a_config_that_cannot_be_written_leaves_no_token(ring, server, monkeypatch):
    def fail(path, obj):
        raise OSError("disk full")
    monkeypatch.setattr(backend, "save_json_atomic", fail)
    with pytest.raises(backend.FreshRSSError, match="couldn't save the settings"):
        backend.connect("rss.example.com", "jason", "apipw")
    assert ring.data == {}


def test_disconnect_removes_login_but_not_other_files(ring, server):
    backend.connect("rss.example.com", "jason", "apipw")
    other = paths.state_dir() / "window.json"
    other.parent.mkdir(parents=True)
    other.write_text("{}")
    backend.disconnect()
    assert ring.data == {} and backend.load_config() == {} and other.exists()
    with pytest.raises(backend.FreshRSSError, match="not connected"):
        backend.load_session()


@pytest.mark.parametrize("content", ["", "not json", "[]", "{}", '{"baseUrl": 5}'])
def test_a_damaged_config_counts_as_not_connected(ring, content):
    path = paths.config_dir() / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text(content)
    assert backend.load_config() == {}


def test_disconnect_works_even_when_the_keyring_is_gone(ring, server, monkeypatch):
    backend.connect("rss.example.com", "jason", "apipw")
    monkeypatch.setattr(secrets, "_keyring", lambda: BrokenKeyring(keyring.errors.NoKeyringError()))
    with pytest.raises(backend.FreshRSSError, match="still in the system keyring"):
        backend.disconnect()
    assert backend.load_config() == {}


def test_a_token_is_never_paired_with_another_servers_address(ring, server, monkeypatch):
    import threading
    monkeypatch.setattr(backend, "login", lambda url, user, password: "token for " + url)
    backend.connect("https://one", "jason", "pw")
    saving, resume = threading.Event(), threading.Event()
    real_save = backend.save_json_atomic

    def slow_save(path, obj):   # the new token is stored, the address isn't yet
        saving.set()
        resume.wait(5)
        real_save(path, obj)
    monkeypatch.setattr(backend, "save_json_atomic", slow_save)
    seen = []
    connecting = threading.Thread(target=backend.connect, args=("https://two", "jason", "pw"))
    loading = threading.Thread(target=lambda: seen.append(backend.load_session()))
    connecting.start()
    assert saving.wait(5)
    loading.start()
    loading.join(0.3)
    resume.set()
    loading.join(5)
    connecting.join(5)
    assert seen == [("https://two", "token for https://two")]
