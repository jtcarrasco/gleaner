"""Client for FreshRSS's Google Reader-compatible API
(<server>/api/greader.php). Failures the user can act on are raised as
FreshRSSError. Every function here blocks: the UI calls them through bridge.py.
"""
import json
import os
import re
import ssl
import threading
import time
from html.parser import HTMLParser
from http.client import HTTPException, HTTPResponse
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urljoin, urlparse
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from gleaner import paths, secrets
from gleaner.errors import NO_KEYRING_MESSAGE, FreshRSSError  # noqa: F401

READING_LIST = "user/-/state/com.google/reading-list"
READ = "user/-/state/com.google/read"
STARRED = "user/-/state/com.google/starred"


# ---------------------------------------------------------------- helpers

def normalize_base_url(base_url: str) -> str:
    """Accept what people paste: add https:// when missing, drop a trailing
    slash and what follows the server's own address: /api/greader.php, or the
    web page's /i/ with whatever it was showing."""
    url = base_url.strip()
    if url and "://" not in url:
        url = "https://" + url
    url = re.sub(r"[?#].*", "", url, flags=re.DOTALL).rstrip("/")
    return re.sub(r"(/api/greader\.php|/i(/index\.php)?)$", "", url).rstrip("/")


def api_url(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + "/api/greader.php" + path


class _TextExtractor(HTMLParser):
    _BLOCK = {"p", "br", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "tr", "blockquote"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


class _FirstImage(HTMLParser):
    """First real <img> in an article: skips tracking pixels (1x1) and
    data: URIs."""

    def __init__(self):
        super().__init__()
        self.src = ""

    def handle_starttag(self, tag, attrs):
        if self.src or tag != "img":
            return
        a = dict(attrs)
        if a.get("width") in ("0", "1") or a.get("height") in ("0", "1"):
            return
        src = (a.get("src") or "").strip()
        if src and not src.startswith("data:"):
            self.src = src


# Qt decodes jpg/png/gif/webp/svg; AVIF and HEIC need extra plugins.
_UNSUPPORTED_IMAGE = (".avif", ".heic", ".heif")


def _path(url: str) -> str:
    """The lowercase path of an address from a feed, "" if it is malformed."""
    try:
        return urlparse(url).path.lower()
    except ValueError:
        return ""


def web_url(url: str, base: str = "") -> str:
    """The full http(s) address, or "" for anything else. Feeds contain
    addresses urllib refuses to parse; one of them must not lose the rest."""
    try:
        url = urljoin(base, url.strip())
        return url if is_web_url(url) else ""
    except ValueError:
        return ""


def _usable_image(url: str, base: str) -> str:
    url = web_url(url, base) if url else ""
    return "" if _path(url).endswith(_UNSUPPORTED_IMAGE) else url


def thumbnail_url(item: dict, html: str, link: str) -> str:
    """An image enclosure if the feed has one, else the first <img> in the
    article. Relative URLs resolve against the article link."""
    for enc in item.get("enclosure") or []:
        href = enc.get("href") or ""
        if (enc.get("type") or "").startswith("image") or \
                _path(href).endswith((".jpg", ".jpeg", ".png", ".gif", ".webp")):
            url = _usable_image(href, link)
            if url:
                return url
    if html:
        finder = _FirstImage()
        finder.feed(html[:MAX_HTML_CHARS])
        return _usable_image(finder.src, link)
    return ""


# Laying out a multi-megabyte text would freeze the window.
MAX_HTML_CHARS = 1_000_000
MAX_TEXT_CHARS = 100_000
CUT_NOTE = "\n\n[This article is very long and was cut here. Open it in the browser to read the rest.]"


def html_to_text(fragment: str) -> str:
    """Article summaries arrive as HTML; the app shows plain text."""
    if not fragment:
        return ""
    parser = _TextExtractor()
    parser.feed(fragment[:MAX_HTML_CHARS])
    parser.close()  # hands over text it was holding back, like a final "Q&A"
    lines = [" ".join(line.split()) for line in "".join(parser.parts).splitlines()]
    text = "\n".join(lines)
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    text = text.strip()
    if len(text) > MAX_TEXT_CHARS or len(fragment) > MAX_HTML_CHARS:
        text = text[:MAX_TEXT_CHARS] + CUT_NOTE
    return text


# ---------------------------------------------------------------- HTTP

# Upper bounds for what we'll accept from the server. The socket timeout only
# limits each read, so a fast or endless response could otherwise exhaust
# memory; reads also have an overall deadline.
MAX_API_BYTES = 32 * 1024 * 1024
MAX_PROBE_BYTES = 64 * 1024
READ_DEADLINE_S = 60
_CHUNK = 64 * 1024


def read_limited(response, limit: int, deadline_s: float = READ_DEADLINE_S) -> bytes:
    """Read an HTTP response body, refusing anything over `limit` bytes (by
    Content-Length up front, and by what actually arrives) or taking longer
    than `deadline_s` overall."""
    declared = (getattr(response, "headers", None) or {}).get("Content-Length")
    if declared and str(declared).isdigit() and int(declared) > limit:
        raise FreshRSSError("the server's response was too large")
    deadline = time.monotonic() + deadline_s
    # read1() returns as soon as any data has arrived (one socket read), so the
    # deadline is checked even while a server trickles bytes; read(n) would
    # block until all n bytes came in.
    streaming = isinstance(response, HTTPResponse)
    read = response.read1 if streaming else response.read
    chunks, size = [], 0
    while True:
        if time.monotonic() > deadline:
            raise FreshRSSError("the server took too long to respond")
        chunk = read(_CHUNK)
        if not chunk:
            break
        size += len(chunk)
        if size > limit:
            raise FreshRSSError("the server's response was too large")
        chunks.append(chunk)
        if not streaming and len(chunk) < _CHUNK:
            break
    return b"".join(chunks)


def _origin(url: str) -> str:
    parts = urlparse(url)
    port = parts.port or {"http": 80, "https": 443}.get(parts.scheme)
    default = port == {"http": 80, "https": 443}.get(parts.scheme)
    return f"{parts.scheme}://{parts.hostname}" + ("" if default else f":{port}")


class _SameServerRedirects(HTTPRedirectHandler):
    """urllib repeats the Authorization header wherever a redirect points, and
    turns a redirected POST into an empty GET. So only GETs are followed, and
    only within the server the user connected to."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = _origin(newurl)
        if req.data is not None or target != _origin(req.full_url):
            raise FreshRSSError(f"the server redirects to {target}. "
                                "Check the address and connect with the final one.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def tls_handlers() -> list:
    """On a Mac, trust what the system trusts, including a certificate
    authority the user added to the Keychain. On Linux Python already does."""
    if not paths.MAC:
        return []
    import truststore
    return [HTTPSHandler(context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT))]


_opener = build_opener(_SameServerRedirects, *tls_handlers())


def urlopen(request: Request, timeout: int):
    return _opener.open(request, timeout=timeout)


def _reason(exc: URLError) -> str:
    """Why a connection failed, without "[Errno 111]"."""
    text = getattr(exc.reason, "strerror", None) or str(exc.reason)
    details = getattr(exc.reason, "args", None)
    if details and isinstance(details[0], tuple) and details[0]:
        text = str(details[0][0])  # a Mac's certificate errors come wrapped
    return text


def _request(url: str, *, token: str = None, data: dict = None, timeout: int = 15) -> bytes:
    headers = {}
    if token:
        headers["Authorization"] = f"GoogleLogin auth={token}"
    body = None
    if data is not None:
        body = urlencode(data, doseq=True).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    request = Request(url, data=body, headers=headers, method="POST" if body is not None else "GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            return read_limited(response, MAX_API_BYTES)
    except HTTPError as exc:
        if exc.code == 401:
            raise FreshRSSError("not authorized: check the username and API password") from exc
        raise FreshRSSError(f"request failed: HTTP {exc.code}") from exc
    except URLError as exc:
        raise FreshRSSError(f"could not reach server: {_reason(exc)}") from exc
    except (OSError, HTTPException) as exc:  # dropped or timed out mid-response
        raise FreshRSSError("could not reach server: the connection was interrupted") from exc


def _get_json(base_url: str, token: str, path: str) -> dict:
    raw = _request(api_url(base_url, path), token=token)
    try:
        return json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise FreshRSSError("server returned invalid JSON") from exc


# ---------------------------------------------------------------- API

def is_web_url(url: str) -> bool:
    try:
        return urlparse(url).scheme in ("http", "https")
    except ValueError:
        return False


def check_is_freshrss(base_url: str) -> None:
    """GET /api/greader.php answers "OK" when the API is enabled. Catches a
    wrong address before the API password is sent anywhere. Only http(s)
    addresses are accepted: urllib would otherwise also open file:// and data:."""
    if not is_web_url(base_url):
        raise FreshRSSError("the server address must start with http:// or https://")
    try:
        with urlopen(Request(api_url(base_url, "")), timeout=10) as response:
            raw = read_limited(response, MAX_PROBE_BYTES)
    except HTTPError as exc:
        raise FreshRSSError(f"{base_url} doesn't look like a FreshRSS server "
                            f"(its /api/greader.php answered HTTP {exc.code})") from exc
    except URLError as exc:
        raise FreshRSSError(f"could not reach {base_url} ({_reason(exc)})") from exc
    except (OSError, HTTPException) as exc:
        raise FreshRSSError(f"could not reach {base_url} (the connection was interrupted)") from exc
    if raw.strip() != b"OK":
        raise FreshRSSError(f"{base_url} answered, but not as a FreshRSS API. Check the address, "
                            "and that API access is on (Settings → Authentication → Allow API access)")


def login(base_url: str, username: str, api_password: str) -> str:
    """ClientLogin with the API password (Settings → Profile → API password in
    FreshRSS, not the web login password). Returns the auth token."""
    raw = _request(api_url(base_url, "/accounts/ClientLogin"),
                   data={"Email": username, "Passwd": api_password})
    for line in raw.decode("utf-8", "replace").splitlines():
        if line.startswith("Auth="):
            return line[len("Auth="):].strip()
    raise FreshRSSError("login failed: no auth token in the response")


def write_token(base_url: str, token: str) -> str:
    """Short-lived token required on every edit request (T=...)."""
    return _request(api_url(base_url, "/reader/api/0/token"), token=token).decode("utf-8").strip()


def favicon_url(icon_url: str, base_url: str) -> str:
    """FreshRSS serves favicons from its own f.php but builds the URL from its
    base_url setting, which is often missing the port (or wrong) behind a
    proxy. Rebuild it on the address the user connected with."""
    if not icon_url:
        return ""
    icon_url = web_url(icon_url, base_url + "/")
    parts = urlparse(icon_url)
    if parts.path.endswith("/f.php"):
        return base_url + "/f.php" + ("?" + parts.query if parts.query else "")
    return icon_url


def overview(base_url: str, token: str) -> dict:
    """Categories and feeds with unread counts, shaped for the UI:
    {"totalUnread": n, "categories": [{"id", "label", "unread",
     "feeds": [{"id", "title", "unread", "iconUrl", "htmlUrl"}]}]}"""
    subs = _get_json(base_url, token, "/reader/api/0/subscription/list?output=json")
    counts = _get_json(base_url, token, "/reader/api/0/unread-count?output=json")
    unread = {c.get("id"): int(c.get("count") or 0) for c in counts.get("unreadcounts") or []}

    categories = {}
    for sub in subs.get("subscriptions") or []:
        cats = sub.get("categories") or [{"id": "user/-/label/Uncategorized", "label": "Uncategorized"}]
        cat = cats[0]
        entry = categories.setdefault(cat.get("id"), {
            "id": cat.get("id"), "label": cat.get("label") or "Uncategorized",
            "unread": unread.get(cat.get("id"), 0), "feeds": []})
        html_url = sub.get("htmlUrl") or ""
        entry["feeds"].append({
            "id": sub.get("id"), "title": sub.get("title") or "",
            "unread": unread.get(sub.get("id"), 0),
            "iconUrl": favicon_url(sub.get("iconUrl") or "", base_url), "htmlUrl": web_url(html_url)})
    for cat in categories.values():
        if not cat["unread"]:
            cat["unread"] = sum(f["unread"] for f in cat["feeds"])
        cat["feeds"].sort(key=lambda f: f["title"].lower())
    ordered = sorted(categories.values(), key=lambda c: c["label"].lower())
    total = unread.get(READING_LIST) or sum(c["unread"] for c in ordered)
    return {"totalUnread": total, "categories": ordered}


def items(base_url: str, token: str, stream_id: str, *, unread_only: bool = True,
          continuation: str = "", count: int = 40) -> dict:
    """Items in a stream (reading list, a label, a feed, or starred), newest
    first. Returns {"items": [...], "continuation": "..."}."""
    params = {"output": "json", "n": count}
    if unread_only:
        params["xt"] = READ
    if continuation:
        params["c"] = continuation
    path = "/reader/api/0/stream/contents/" + quote(stream_id, safe="") + "?" + urlencode(params)
    data = _get_json(base_url, token, path)
    out = []
    for it in data.get("items") or []:
        cats = it.get("categories") or []
        link = ""
        for key in ("canonical", "alternate"):
            if it.get(key):
                link = it[key][0].get("href") or ""
                break
        origin = it.get("origin") or {}
        html = ((it.get("summary") or it.get("content") or {}).get("content")) or ""
        out.append({
            "id": it.get("id"),
            "title": it.get("title") or "(untitled)",
            "published": int(it.get("published") or 0),
            "author": it.get("author") or "",
            # Feed-supplied: only web links, so "open in browser" can't launch
            # file:// or app-handler URLs from a hostile feed.
            "url": web_url(link),
            "feedId": origin.get("streamId") or "",
            "feedTitle": origin.get("title") or "",
            "read": READ in cats,
            "starred": STARRED in cats,
            "summary": html_to_text(html),
            "thumbnail": thumbnail_url(it, html, link),
        })
    return {"items": out, "continuation": data.get("continuation") or ""}


def edit_tag(base_url: str, token: str, item_ids: list, *, add: str = "", remove: str = "") -> None:
    data = {"T": write_token(base_url, token), "i": list(item_ids)}
    if add:
        data["a"] = add
    if remove:
        data["r"] = remove
    _request(api_url(base_url, "/reader/api/0/edit-tag"), token=token, data=data)


def mark_all_read(base_url: str, token: str, stream_id: str, before_ts: int = 0) -> None:
    """Marks everything in the stream read up to before_ts (seconds; now if 0),
    so items that arrive while the user reads aren't swept up."""
    ts_us = int((before_ts or time.time()) * 1_000_000)
    _request(api_url(base_url, "/reader/api/0/mark-all-as-read"), token=token,
             data={"T": write_token(base_url, token), "s": stream_id, "ts": ts_us})


# ---------------------------------------------------------------- session

# The address and token are saved in two places. The lock keeps a reader from
# seeing one server's address with another server's token.
_session_lock = threading.Lock()


def _config_path() -> Path:
    return paths.config_dir() / "config.json"


def save_json_atomic(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj), encoding="utf-8")
    os.replace(tmp, path)


def load_config() -> dict:
    """{"baseUrl", "username"}, or {} when not connected (or the file is damaged)."""
    try:
        config = json.loads(_config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(config, dict) or not isinstance(config.get("baseUrl"), str):
        return {}
    return config


def load_session() -> tuple[str, str]:
    """(base_url, token) of the saved connection."""
    with _session_lock:
        base_url = load_config().get("baseUrl")
        token = secrets.load_token() if base_url else None
    if not token:
        raise FreshRSSError("not connected: enter the server address and API password")
    return base_url, token


def retry_login() -> None:
    """The user asked again, so the Keychain may be asked again too."""
    secrets.forget_refusal()


def connect(base_url: str, username: str, api_password: str) -> dict:
    """Log in and return the overview. Nothing is saved unless all of it works."""
    base_url = normalize_base_url(base_url)
    check_is_freshrss(base_url)
    token = login(base_url, username, api_password)
    result = overview(base_url, token)
    with _session_lock:
        secrets.store_token(token)
        try:
            save_json_atomic(_config_path(), {"baseUrl": base_url, "username": username})
        except OSError as exc:
            secrets.clear_token()
            raise FreshRSSError(f"couldn't save the settings: {exc.strerror or exc}") from exc
    return result


def disconnect() -> None:
    # The config goes first, so a missing keyring can't keep the user connected.
    with _session_lock:
        _config_path().unlink(missing_ok=True)
        secrets.clear_token()
