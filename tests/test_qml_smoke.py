import re
from unittest.mock import patch

from PySide6.QtGui import QColor

from fakes import FakeBackend, item
from gleaner import app
from gleaner import backend as real_backend
from gleaner.errors import FreshRSSError

READING_LIST = real_backend.READING_LIST


def test_setup_is_shown_until_connected(window):
    w = window(FakeBackend(configured=False))
    assert w.shown("setup") and not w.shown("sidebar")
    w.find("urlField").setProperty("text", "rss.example.com")
    w.find("userField").setProperty("text", "jason")
    w.find("passwordField").setProperty("text", "apipw")
    w.click("connectButton")
    assert w.fake.named("connect") == [("rss.example.com", "jason", "apipw")]
    assert not w.shown("setup") and w.shown("sidebar")
    assert w.find("passwordField").property("text") == ""


def test_a_failed_connect_explains_itself_and_keeps_the_form(window):
    fake = FakeBackend(configured=False)
    fake.fail["connect"] = [FreshRSSError("no system keyring is running")]
    w = window(fake)
    w.find("urlField").setProperty("text", "x")
    w.find("userField").setProperty("text", "jason")
    w.find("passwordField").setProperty("text", "pw")
    w.click("connectButton")
    assert "no system keyring" in w.find("setupError").property("text")
    assert w.shown("setup") and w.find("connectButton").property("enabled")
    assert w.find("passwordField").property("text") == "pw"


def test_connect_needs_every_field(window):
    w = window(FakeBackend(configured=False))
    assert not w.find("connectButton").property("enabled")


def test_the_sidebar_lists_categories_and_unfolds_feeds(window):
    w = window()
    rows = w.reader.property("sidebarRows").toVariant()
    assert [r["label"] for r in rows] == ["All articles", "Starred", "Tech"]
    assert w.reader.property("counts").toVariant()["user/-/label/Tech"] == 3
    w.reader.toggleFolder("user/-/label/Tech")
    rows = w.reader.property("sidebarRows").toVariant()
    assert [r["label"] for r in rows] == ["All articles", "Starred", "Tech", "One"]


def test_three_panes_when_wide_and_one_when_narrow(window):
    w = window(width=1280)
    panes = ("sidebar", "articleList", "articleView")
    assert [w.shown(p) for p in panes] == [True, True, True]
    w.root.setProperty("width", 700)
    w.idle()
    assert [w.shown(p) for p in panes] == [True, False, False]
    w.reader.openStream("feed/1", "One")
    w.idle()
    assert [w.shown(p) for p in panes] == [False, True, False]
    w.reader.openArticle(0)
    w.idle()
    assert [w.shown(p) for p in panes] == [False, False, True]
    w.click("backButton")
    assert [w.shown(p) for p in panes] == [False, True, False]
    w.click("backButton")
    assert [w.shown(p) for p in panes] == [True, False, False]


def test_opening_an_article_marks_it_read_and_updates_every_count(window):
    w = window()
    w.reader.openArticle(0)
    w.idle()
    assert w.fake.named("edit_tag") == [(("a",), w.fake.READ, "")]
    assert w.rows("read") == [True, False]
    counts = w.reader.property("counts").toVariant()
    assert (counts[READING_LIST], counts["user/-/label/Tech"], counts["feed/1"]) == (2, 2, 2)


def test_a_failed_edit_rolls_the_row_and_counts_back(window):
    w = window()
    w.fake.fail["edit_tag"] = [FreshRSSError("could not reach server")]
    w.reader.openArticle(0)
    assert w.rows("read") == [True, False]
    w.idle()
    assert w.rows("read") == [False, False]
    assert w.reader.property("counts").toVariant()["feed/1"] == 3
    assert "could not reach server" in w.find("errorText").property("text")
    assert w.shown("errorBar")


def test_more_pages_are_added_without_repeats(window):
    fake = FakeBackend()
    w = window(fake)
    fake.pages[READING_LIST] = {"items": [item("b"), item("c")], "continuation": ""}
    w.reader.loadMore()
    w.idle()
    assert w.rows("itemId") == ["a", "b", "c"]
    calls = len(fake.named("items"))
    w.reader.loadMore()   # no further page
    w.idle()
    assert len(fake.named("items")) == calls


def test_mark_all_read_asks_first(window):
    w = window()
    w.click("markAllButton")
    assert w.fake.named("mark_all_read") == []
    w.click("markAllButton")
    assert len(w.fake.named("mark_all_read")) == 1
    assert len(w.fake.named("items")) == 2   # the unread list is loaded again


def test_the_unread_filter_reloads_the_list(window):
    w = window()
    w.reader.filterUnread(False)
    w.idle()
    assert [c[1] for c in w.fake.named("items")] == [True, False]


def hostile_page():
    body = ('<p>Hello</p><script>alert(1)</script><a href="javascript:alert(2)">click</a>'
            '<img src="file:///etc/passwd"><b>bold</b>')
    data = {"items": [{"id": "x", "title": "<img src=x> title", "summary": {"content": body}, "origin": {},
                       "categories": [], "canonical": [{"href": "javascript:alert(3)"}]}]}
    with patch.object(real_backend, "_get_json", return_value=data):
        return real_backend.items("http://rss", "tok", READING_LIST)


def test_hostile_articles_are_plain_text_and_open_nothing(window, opened):
    fake = FakeBackend()
    fake.pages[READING_LIST] = hostile_page()
    w = window(fake)
    w.reader.openArticle(0)
    w.idle()
    assert w.find("articleText").property("text") == "Hello\nclickbold"
    assert w.find("articleTitle").property("text") == "<img src=x> title"
    assert w.find("heroImage").property("source").toString() == ""
    assert not w.find("openButton").property("enabled")
    w.reader.openInBrowser()
    for url in ("javascript:alert(1)", "file:///etc/passwd", "steam://run/1", "", "HTTPS://ok.example/a"):
        w.bridge.openLink(url)
    assert opened == ["https://ok.example/a"]


def test_a_huge_article_stays_responsive(window, qtbot):
    import time
    data = {"items": [{"id": "x", "title": "big", "origin": {}, "categories": [],
                       "summary": {"content": "<p>word " + "word " * 1_000_000 + "</p>"}}]}
    with patch.object(real_backend, "_get_json", return_value=data):
        page = real_backend.items("http://rss", "tok", READING_LIST)
    assert len(page["items"][0]["summary"]) < 101_000
    assert "Open it in the browser" in page["items"][0]["summary"]
    fake = FakeBackend()
    fake.pages[READING_LIST] = page
    w = window(fake)
    started = time.monotonic()
    w.reader.openArticle(0)
    w.root.grabWindow()
    assert time.monotonic() - started < 2


def test_disconnect_asks_first_and_returns_to_setup(window):
    w = window()
    w.click("settingsButton")
    assert w.shown("setup")
    w.click("disconnectButton")
    assert w.fake.named("disconnect") == []
    w.click("disconnectButton")
    assert w.fake.named("disconnect") == [()]
    assert w.shown("setup") and not w.shown("sidebar")
    assert w.rows("itemId") == []


def test_every_text_is_plain_text():
    """Text defaults to AutoText, which renders HTML it thinks it sees."""
    for path in app.QML_DIR.glob("*.qml"):
        source = path.read_text()
        for block in re.split(r"\bText \{", source)[1:]:
            assert "textFormat: Text.PlainText" in block[:900], path.name
        assert "openUrlExternally" not in source


def test_filled_buttons_have_readable_text(window):
    w = window(FakeBackend(configured=False))
    text = w.find("connectButton").property("contentItem").property("color")
    fill = w.js("String(Theme.accent)")

    def luminance(color):
        parts = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                 for c in (color.redF(), color.greenF(), color.blueF())]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
    light, dark = sorted((luminance(text), luminance(QColor(fill))), reverse=True)
    assert (light + 0.05) / (dark + 0.05) >= 4.5


def test_refreshing_by_hand_clears_an_old_error(window):
    w = window()
    w.fake.fail["edit_tag"] = [FreshRSSError("could not reach server")]
    w.reader.openArticle(0)
    w.idle()
    w.bridge.refresh()   # the timer's refresh: the user may not have seen it yet
    w.idle()
    assert w.shown("errorBar")
    w.reader.refresh()
    w.idle()
    assert not w.shown("errorBar")
