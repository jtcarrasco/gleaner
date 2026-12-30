"""The backend against real HTTP servers on localhost."""
import http.server
import json
import threading
from urllib.parse import parse_qs

import pytest

from gleaner import backend, secrets
from test_secrets import MemoryKeyring


class Server(http.server.ThreadingHTTPServer):
    """A tiny FreshRSS under /rss, or a redirect to `redirect` + path."""
    daemon_threads = True

    def __init__(self, redirect=None):
        super().__init__(("127.0.0.1", 0), Handler)
        self.redirect = redirect
        self.requests = []
        self.origin = f"http://127.0.0.1:{self.server_address[1]}"
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Handler(http.server.BaseHTTPRequestHandler):
    def _answer(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        auth = self.headers.get("Authorization")
        self.server.requests.append((self.command, self.path, auth, body))
        if self.server.redirect is not None and not self.path.startswith("/moved"):
            self.send_response(302)
            self.send_header("Location", self.server.redirect + "/moved" + self.path)
            self.end_headers()
            return
        path = self.path.split("/api/greader.php", 1)[-1].split("?")[0]
        if path == "":
            return self._send("OK")
        if path == "/accounts/ClientLogin":
            good = parse_qs(body) == {"Email": ["jason"], "Passwd": ["apipw"]}
            return self._send("SID=x\nAuth=jason/s3cret\n") if good else self._send("no", 401)
        if auth != "GoogleLogin auth=jason/s3cret":
            return self._send("no", 401)
        replies = {
            "/reader/api/0/token": "EDIT",
            "/reader/api/0/edit-tag": "OK",
            "/reader/api/0/subscription/list": json.dumps({"subscriptions": [
                {"id": "feed/1", "title": "One", "htmlUrl": "https://one.example/"},
                {"id": "feed/2", "title": "Two", "htmlUrl": "file:///etc/passwd"}]}),
            "/reader/api/0/unread-count": json.dumps({"unreadcounts": [{"id": "feed/1", "count": 2}]}),
        }
        return self._send(replies[path]) if path in replies else self._send("?", 404)

    do_GET = do_POST = _answer

    def _send(self, text, status=200):
        self.send_response(status)
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text.encode())

    def log_message(self, *args):
        pass


@pytest.fixture
def serve():
    servers = []

    def start(**kwargs):
        servers.append(Server(**kwargs))
        return servers[-1]
    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    ring = MemoryKeyring()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(secrets, "_keyring", lambda: ring)


def test_connect_and_edit_under_a_sub_path(serve):
    server = serve()
    result = backend.connect(server.origin + "/rss/api/greader.php", "jason", "apipw")
    assert result["totalUnread"] == 2
    backend.edit_tag(*backend.load_session(), ["i1"], add=backend.READ)
    method, path, _, body = server.requests[-1]
    assert (method, path) == ("POST", "/rss/api/greader.php/reader/api/0/edit-tag")
    assert parse_qs(body) == {"T": ["EDIT"], "i": ["i1"], "a": [backend.READ]}


def test_wrong_password(serve):
    with pytest.raises(backend.FreshRSSError, match="not authorized"):
        backend.connect(serve().origin, "jason", "nope")


def test_feed_site_links_are_web_only(serve):
    feeds = backend.connect(serve().origin, "jason", "apipw")["categories"][0]["feeds"]
    assert [f["htmlUrl"] for f in feeds] == ["https://one.example/", ""]


def test_nothing_is_sent_to_another_server_by_a_redirect(serve):
    other = serve()
    server = serve(redirect=other.origin)
    calls = [lambda: backend.check_is_freshrss(server.origin),
             lambda: backend.login(server.origin, "jason", "apipw"),
             lambda: backend.overview(server.origin, "jason/s3cret"),
             lambda: backend.write_token(server.origin, "jason/s3cret")]
    for call in calls:
        with pytest.raises(backend.FreshRSSError, match=f"redirects to {other.origin}"):
            call()
    assert other.requests == []


def test_a_redirect_on_the_same_server_is_followed_for_loads_only(serve):
    server = serve(redirect="")
    assert backend.overview(server.origin, "jason/s3cret")["totalUnread"] == 2
    # urllib would turn a redirected POST into a GET and drop the edit.
    with pytest.raises(backend.FreshRSSError, match="redirects"):
        backend.login(server.origin, "jason", "apipw")
