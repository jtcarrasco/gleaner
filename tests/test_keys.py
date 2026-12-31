import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

import fakes
from fakes import FakeBackend, item
from gleaner.backend import READING_LIST

KEYS = {"Down": Qt.Key.Key_Down, "Up": Qt.Key.Key_Up, "Home": Qt.Key.Key_Home, "End": Qt.Key.Key_End,
        "Enter": Qt.Key.Key_Return, "Esc": Qt.Key.Key_Escape, "PageDown": Qt.Key.Key_PageDown,
        "PageUp": Qt.Key.Key_PageUp, "Tab": Qt.Key.Key_Tab}


@pytest.fixture
def fake(monkeypatch):
    categories = [{"id": f"c{n}", "label": f"Cat {n}", "unread": 10, "feeds": [
        {"id": f"f{n}", "title": f"Feed {n}", "unread": 10, "iconUrl": "", "htmlUrl": ""}]} for n in range(3)]
    monkeypatch.setattr(fakes, "OVERVIEW", {"totalUnread": 30, "categories": categories})
    fake = FakeBackend()
    items = [dict(item(f"i{n}", read=n in (1, 2)), url=f"https://x/{n}", feedId="f0") for n in range(30)]
    fake.pages[READING_LIST] = {"items": items, "continuation": "c2"}
    return fake


@pytest.fixture
def press():
    def keys(w, *names):
        for name in names:
            if name in KEYS:
                QTest.keyClick(w.root, KEYS[name])
            else:
                shift = Qt.KeyboardModifier.ShiftModifier if name.isupper() or name == "?" else Qt.KeyboardModifier.NoModifier
                QTest.keyClick(w.root, name, shift)
        w.idle()
    return keys


def cursor(w):
    return w.reader.property("cursor")


def article(w):
    return w.js("reader.article ? reader.article.itemId : null")


def test_j_k_and_arrows_move_the_selection(window, fake, press):
    w = window(fake)
    press(w, "j")
    assert cursor(w) == 1
    press(w, "Down", "Down", "k", "Up")
    assert cursor(w) == 1
    press(w, "k", "k", "k")
    assert cursor(w) == 0
    assert article(w) is None and fake.named("edit_tag") == []


def test_home_and_end(window, fake, press):
    w = window(fake)
    press(w, "End")
    assert cursor(w) == 29
    press(w, "Home")
    assert cursor(w) == 0


def test_h_jumps_to_the_next_unread(window, fake, press):
    w = window(fake)
    press(w, "h")
    assert cursor(w) == 3


def test_enter_opens_and_j_then_opens_the_next(window, fake, press):
    w = window(fake)
    press(w, "Enter")
    assert article(w) == "i0"
    press(w, "j")
    assert article(w) == "i1"
    press(w, "h")
    assert article(w) == "i3"
    assert [ids for ids, add, _ in fake.named("edit_tag")] == [("i0",), ("i3",)]


def test_escape_closes_the_article_on_a_wide_window(window, fake, press):
    w = window(fake)
    press(w, "Enter", "Esc")
    assert article(w) is None and cursor(w) == 0
    press(w, "j")
    assert cursor(w) == 1 and article(w) is None
    press(w, "Esc", "Esc")
    assert w.shown("articleList") and w.root.property("visible")


def test_r_and_f_toggle_the_selected_row(window, fake, press):
    w = window(fake)
    press(w, "r")
    press(w, "f")
    press(w, "r")
    press(w, "f")
    assert fake.named("edit_tag") == [(("i0",), fake.READ, ""), (("i0",), fake.STARRED, ""),
                                      (("i0",), "", fake.READ), (("i0",), "", fake.STARRED)]


def test_r_acts_on_the_open_article_not_the_list(window, fake, press):
    w = window(fake)
    press(w, "Enter")
    w.reader.setProperty("cursor", 5)
    press(w, "r")
    assert fake.named("edit_tag")[-1] == (("i0",), "", fake.READ)


def test_space_opens_the_browser_and_marks_read(window, fake, press, opened):
    w = window(fake)
    press(w, " ")
    assert opened == ["https://x/0"]
    assert fake.named("edit_tag") == [(("i0",), fake.READ, "")]
    press(w, "j", "Enter", " ")
    assert opened == ["https://x/0", "https://x/1"]


def test_m_loads_more(window, fake, press):
    w = window(fake)
    press(w, "m")
    assert fake.named("items")[-1] == (READING_LIST, True, "c2")


def test_the_next_page_is_fetched_near_the_end(window, fake, press):
    w = window(fake)
    calls = len(fake.named("items"))
    w.reader.setProperty("cursor", 23)
    press(w, "j")
    assert len(fake.named("items")) == calls
    press(w, "j")
    assert len(fake.named("items")) == calls + 1 and fake.named("items")[-1][2] == "c2"


def test_u_flips_unread_only(window, fake, press):
    w = window(fake)
    press(w, "u")
    press(w, "u")
    assert [c[1] for c in fake.named("items")] == [True, False, True]


@pytest.mark.parametrize("key", ["q", "R"])
def test_refresh(window, fake, press, key):
    w = window(fake)
    press(w, key)
    assert len(fake.named("overview")) == 2 and len(fake.named("items")) == 2


def test_n_and_p_step_through_the_sidebar(window, fake, press):
    w = window(fake)
    stream = lambda: w.reader.property("streamId")  # noqa: E731
    press(w, "n", "n")
    assert stream() == "c0"
    press(w, "o")
    press(w, "n")
    assert stream() == "f0"
    press(w, "o")   # on a feed: folds its category and selects it
    assert stream() == "c0"
    press(w, "n")
    assert stream() == "c1"
    press(w, "p", "p", "p", "p")
    assert stream() == READING_LIST


def test_page_keys_scroll_the_article(window, fake, press):
    fake.pages[READING_LIST]["items"][0]["summary"] = "line\n" * 400
    w = window(fake)
    press(w, "Enter")
    press(w, "PageDown", "PageDown")
    lower = w.find("articleScroller").property("contentY")
    assert lower > 500
    press(w, "PageUp")
    assert 0 < w.find("articleScroller").property("contentY") < lower
    press(w, "PageUp", "PageUp")
    assert w.find("articleScroller").property("contentY") == 0


@pytest.mark.parametrize("key", [",", "?"])
def test_settings_show_the_key_list_and_ignore_reading_keys(window, fake, press, key):
    w = window(fake)
    press(w, key)
    assert w.shown("setup") and w.shown("keysHelp")
    press(w, "j", "r", "n")
    assert cursor(w) == 0 and fake.named("edit_tag") == []
    press(w, key)
    assert not w.shown("setup")
    press(w, key, "Esc", "j")
    assert not w.shown("setup") and cursor(w) == 1


def test_typing_in_a_field_is_only_typing(window, fake, press):
    w = window(fake)
    press(w, ",")
    w.find("userField").setProperty("text", "")
    w.find("userField").forceActiveFocus()
    press(w, "j", ",", "q", "?")
    assert w.find("userField").property("text") == "j,q?"
    assert len(fake.named("overview")) == 1
    press(w, "Esc", "j")
    assert not w.shown("setup") and cursor(w) == 1


def test_a_clicked_button_does_not_take_the_space_key(window, fake, press, opened):
    w = window(fake)
    button = w.find("refreshButton")
    spot = button.mapToScene(button.boundingRect().center()).toPoint()
    QTest.mouseClick(w.root, Qt.MouseButton.LeftButton, pos=spot)
    w.idle()
    assert len(fake.named("overview")) == 2
    press(w, " ")
    assert opened == ["https://x/0"] and len(fake.named("overview")) == 2


def test_shortcuts_with_ctrl_are_left_alone(window, fake, press):
    w = window(fake)
    QTest.keyClick(w.root, "r", Qt.KeyboardModifier.ControlModifier)
    w.idle()
    assert fake.named("edit_tag") == []


def test_narrow_window_from_home_to_article_and_back(window, fake, press):
    w = window(fake, width=700)
    assert w.shown("sidebar")
    fake.pages["c0"] = fake.pages[READING_LIST]
    press(w, "j", "j")
    assert w.reader.property("homeCursor") == 2 and cursor(w) == 0
    press(w, "Enter")
    assert w.shown("articleList") and w.reader.property("streamId") == "c0"
    press(w, "j", "Enter")
    assert w.shown("articleView") and article(w) == "i1"
    press(w, "Esc")
    assert w.shown("articleList")
    press(w, "j")
    assert w.shown("articleList") and cursor(w) == 2
    press(w, "Esc")
    assert w.shown("sidebar")
    press(w, "Esc")
    assert w.shown("sidebar")


def test_the_key_list_names_every_key(window, fake):
    w = window(fake)
    listed = " ".join(entry["key"] for entry in w.js("setup.keyList"))
    for key in ("j", "k", "h", "n", "p", "o", "r", "f", "m", "u", "q", "R", "Home", "End", "Enter", "Space",
                "Page Up", "Esc", ",", "?"):
        assert key in listed


def test_the_settings_page_scrolls_from_the_keyboard(window, fake, press):
    w = window(fake)
    y = lambda: w.find("setup").property("contentY")  # noqa: E731
    press(w, ",")
    assert y() == 0
    press(w, "j", "Down")
    small = y()
    assert small > 0
    press(w, "PageDown")
    assert y() > small
    press(w, "Home")
    assert y() == 0
    press(w, "Esc")
    press(w, "?")
    help_top = w.find("keysHelp").property("y")
    assert 0 < y() <= help_top + 40
    assert help_top + 40 - y() < 200   # the list starts near the top of the window


def test_enter_presses_the_button_tab_is_on(window, fake, press):
    w = window(fake)
    seen = []
    for _ in range(12):   # Tab to the sidebar's first category
        press(w, "Tab")
        seen.append(w.js("window.activeFocusItem.Accessible.name || ''"))
        if "Cat 0" in seen[-1]:
            break
    assert "Cat 0" in seen[-1], seen
    press(w, "Enter")
    assert w.reader.property("streamId") == "c0"
    assert article(w) is None
