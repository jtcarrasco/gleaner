"""How Gleaner behaves on a Mac. Most of it is checked on Linux too; what
needs the real system is marked mac_only."""
import subprocess
import sys
import threading

import pytest

from gleaner import desktop

mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="needs a Mac")


# ------------------------------------------------------------ platform split

def test_importing_the_app_on_a_mac_needs_no_dbus():
    code = ("import sys, urllib.request; sys.platform = 'darwin'; sys.modules.update(jeepney=None, secretstorage=None); "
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
