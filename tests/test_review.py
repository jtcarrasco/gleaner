"""Problems found in the review before the first release."""
import json
from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QWindow
from PySide6.QtTest import QTest

import fakes
from fakes import FakeBackend, item
from gleaner import app, backend
from gleaner.backend import READING_LIST
from gleaner.errors import FreshRSSError

BAD = "http://[broken/x"


def press(w, *keys):
    for key in keys:
        QTest.keyClick(w.root, key)
    w.idle()


def tab_to(w, name):
    for _ in range(40):
        press(w, Qt.Key.Key_Tab)
        if w.js("window.activeFocusItem ? String(window.activeFocusItem.text || window.activeFocusItem.label || '') : ''") == name:
            return
    raise AssertionError(f"Tab never reached {name}")


def articles(count):
    return [dict(item(f"i{n}"), url=f"https://x/{n}") for n in range(count)]


# ---- Feeds

@pytest.mark.parametrize("broken", [
    {"canonical": [{"href": BAD}]},
    {"summary": {"content": f'<img src="{BAD}">text'}},
    {"enclosure": [{"href": BAD, "type": "image/png"}]},
    {"enclosure": [{"href": BAD}]},
    {"canonical": [{"href": BAD}], "summary": {"content": '<img src="a.png">text'}},
])
def test_one_broken_address_does_not_lose_the_page(broken):
    data = {"items": [{"id": "bad", "title": "Bad", **broken},
                      {"id": "good", "canonical": [{"href": "https://ok/"}]}]}
    with patch.object(backend, "_request", return_value=json.dumps(data).encode()):
        bad, good = backend.items("https://rss", "t", READING_LIST)["items"]
    assert (bad["url"], bad["thumbnail"], good["url"]) == ("", "", "https://ok/")


def test_a_broken_feed_address_does_not_lose_the_sidebar():
    replies = [{"subscriptions": [{"id": "feed/1", "title": "One", "htmlUrl": BAD, "iconUrl": BAD}]}, {"unreadcounts": []}]
    with patch.object(backend, "_request", side_effect=[json.dumps(r).encode() for r in replies]):
        feed = backend.overview("https://rss", "t")["categories"][0]["feeds"][0]
    assert (feed["title"], feed["htmlUrl"], feed["iconUrl"]) == ("One", "", "")


@pytest.mark.parametrize("html,text", [
    ("Our weekly Q&A", "Our weekly Q&A"), ("<p>one</p>Closing thoughts from AT&T", "one\nClosing thoughts from AT&T"),
    ("a < b", "a < b")])
def test_text_at_the_end_is_kept(html, text):
    assert backend.html_to_text(html).replace("\n\n", "\n") == text


def test_the_image_search_is_limited():
    late = "x" * backend.MAX_HTML_CHARS + '<img src="https://x/a.png">'
    assert backend.thumbnail_url({}, late, "https://x/") == ""


@pytest.mark.parametrize("pasted", ["https://h/rss/i/?a=normal&get=c_1", "https://h/rss/i/index.php?x#y", "https://h/rss/i/",
                                    "https://h/rss/i/index.php", "https://h/rss/?rid=1", "h/rss/api/greader.php#a"])
def test_an_address_copied_from_the_browser_works(pasted):
    assert backend.normalize_base_url(pasted) == "https://h/rss"


# ---- Focus

def test_keys_go_back_to_the_list_after_mark_all(window):
    fake = FakeBackend()
    fake.pages[READING_LIST] = {"items": articles(4), "continuation": ""}
    w = window(fake)
    tab_to(w, "Mark all read")
    press(w, Qt.Key.Key_Return, Qt.Key.Key_Return)
    assert len(fake.named("mark_all_read")) == 1
    press(w, Qt.Key.Key_J, Qt.Key.Key_Return)
    assert w.js("reader.article.itemId") == "i1"
    assert w.reader.property("confirmMarkAll") is False


def test_keys_go_back_to_the_list_when_the_focused_button_disappears(window, opened):
    fake = FakeBackend()
    fake.pages[READING_LIST] = {"items": articles(4), "continuation": ""}
    w = window(fake)
    fake.fail["overview"] = [FreshRSSError("could not reach server")]
    w.bridge.refresh()
    w.idle()
    tab_to(w, "Dismiss")
    press(w, Qt.Key.Key_Return)
    assert not w.shown("errorBar")
    press(w, Qt.Key.Key_Space)
    assert opened == ["https://x/0"]


# ---- Loading

@pytest.mark.parametrize("last", ["items", "overview"])
def test_a_failed_list_never_says_there_is_nothing(window, last):
    fake = FakeBackend()
    fake.fail = {"items": [FreshRSSError("offline")], "overview": [FreshRSSError("offline")]}
    w = window(fake)
    w.reader.setProperty("errorOp", last)
    assert w.find("emptyText").property("text") == "Couldn't load this list."
    w.js("reader.clearError()")
    assert w.find("emptyText").property("text") == "Couldn't load this list."
    w.bridge.refresh()   # the 5-minute check finds the server again
    w.idle()
    assert w.rows("itemId") == ["a", "b"]


def test_new_articles_fill_an_empty_list(window, monkeypatch):
    fake = FakeBackend()
    fake.pages[READING_LIST] = {"items": [], "continuation": ""}
    w = window(fake)
    fake.pages[READING_LIST] = {"items": [item("new")], "continuation": ""}
    w.bridge.refresh()
    w.idle()
    assert w.rows("itemId") == ["new"]


def test_refresh_keeps_the_place_of_the_open_article(window):
    fake = FakeBackend()
    fake.pages[READING_LIST] = {"items": articles(8), "continuation": ""}
    w = window(fake)
    w.reader.openArticle(5)
    w.reader.refresh()
    w.idle()
    assert w.reader.property("cursor") == 5
    fake.pages[READING_LIST] = {"items": articles(3), "continuation": ""}   # it's read now, so it's gone
    w.reader.refresh()
    w.idle()
    press(w, Qt.Key.Key_J)
    assert w.js("reader.article.itemId") == "i0"


def test_a_narrow_window_is_never_blank(window):
    fake = FakeBackend()
    fake.fail = {"items": [FreshRSSError("offline")], "overview": [FreshRSSError("offline")]}
    w = window(fake, width=500)
    assert w.js("reader.sidebarRows.map(function(r) { return r.label })") == ["All articles", "Starred"]


# ---- Window

def test_a_second_launch_keeps_the_window_maximized(window):
    w = window()
    w.root.showMaximized()
    w.idle()
    app.raise_window(w.root, "")
    w.idle()
    assert w.root.visibility() == QWindow.Visibility.Maximized


def test_rows_grow_with_the_font(window):
    before = QGuiApplication.font()
    large = QGuiApplication.font()
    large.setPixelSize(27)
    QGuiApplication.setFont(large)
    try:
        fake = FakeBackend()
        fake.pages[READING_LIST] = {"items": [dict(item("a"), title="A long title that needs two lines " * 4)], "continuation": ""}
        w = window(fake)
        assert w.js("Theme.body") > 20
        row, text = w.js("[articles.rowHeight, articles.textHeight]")
        assert row >= text + 8
        assert w.js("sidebar.rowHeight") >= w.js("Theme.body") * 1.3 + 8
    finally:
        QGuiApplication.setFont(before)


def test_an_unencrypted_address_is_pointed_out(window):
    w = window(FakeBackend(configured=False))
    for address, shown in (("http://rss.lan", True), ("https://rss.lan", False), ("rss.lan", False), ("HTTP://x", True),
                           ("http://127.0.0.1:80", False), ("http://localhost", False)):
        w.find("urlField").setProperty("text", address)
        assert w.shown("httpNote") is shown, address
