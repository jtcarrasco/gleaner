import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6 import QtQuick  # noqa: E402, F401  (typed windows and items)
from PySide6.QtCore import QMetaObject, QObject  # noqa: E402
from PySide6.QtQml import QQmlExpression, qmlContext  # noqa: E402

from fakes import FakeBackend  # noqa: E402
from gleaner import app  # noqa: E402
from gleaner import desktop as desktop_module  # noqa: E402
from gleaner import desktop_linux  # noqa: E402
from gleaner import bridge as bridge_module  # noqa: E402
from gleaner import paths, secrets  # noqa: E402
from gleaner.bridge import Backend  # noqa: E402


@pytest.fixture(autouse=True)
def nothing_real(tmp_path, monkeypatch):
    """No test touches the user's own files or login, on either system. Tests
    see Linux unless they ask for a Mac."""
    monkeypatch.setattr(paths, "MAC", False)
    monkeypatch.setattr(desktop_module, "platform", desktop_linux)
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))

    def no_keyring():
        raise RuntimeError("a test reached for the real keyring")
    monkeypatch.setattr(secrets, "real_keyring", secrets._keyring, raising=False)
    monkeypatch.setattr(secrets, "_keyring", no_keyring)
    monkeypatch.setattr(secrets, "_known", None)
    monkeypatch.setattr(secrets, "_refused", False)


class FakeDesktop(desktop_module.Desktop):
    """The real settings object without D-Bus or files."""
    def __init__(self):
        super().__init__()
        self.sent = []
        self.refreshes = 0

    def _save(self):
        pass

    def set(self, scheme, accent):
        self._set_appearance(scheme, accent)

    def refreshAppearance(self):
        self.refreshes += 1

    def notify(self, count):
        self.sent.append(count)


class Window:
    def __init__(self, qtbot, fake, width=1280):
        self.qtbot, self.fake = qtbot, fake
        self.bridge = Backend(api=fake)
        self.warnings = []
        self.desktop = FakeDesktop()
        self.engine = app.create_engine(self.bridge, self.desktop, on_warnings=self.warnings.extend)
        assert self.engine.rootObjects(), self.warnings
        self.root = self.engine.rootObjects()[0]
        self.root.setProperty("width", width)
        self.idle()

    def idle(self):
        self.qtbot.wait(20)
        self.qtbot.waitUntil(lambda: not self.bridge.busy, timeout=5000)
        self.qtbot.wait(20)

    def find(self, name):
        found = self.root.findChild(QObject, name)
        assert found is not None, name
        return found

    def shown(self, name):
        found = self.root.findChild(QObject, name)
        return bool(found) and found.property("visible")

    def click(self, name):
        QMetaObject.invokeMethod(self.find(name), "clicked")
        self.idle()

    @property
    def reader(self):
        return self.find("reader")

    def js(self, expression):
        """Evaluate QML as Main.qml sees it (reader, window, Theme...)."""
        query = QQmlExpression(qmlContext(self.root), self.root, "JSON.stringify(%s)" % expression)
        value = query.evaluate()
        assert not query.hasError(), query.error().toString()
        value = value[0] if isinstance(value, tuple) else value
        return json.loads(value) if value else None

    def rows(self, role):
        return self.js("(function() { var out = []; for (var i = 0; i < reader.items.count; i++) "
                       "out.push(reader.items.get(i).%s); return out })()" % role)

    def close(self):
        for gate in self.fake.gates.values():
            gate.set()
        self.bridge.shutdown()
        self.engine.deleteLater()


@pytest.fixture
def opened():
    return []


@pytest.fixture
def window(qtbot, monkeypatch, opened):
    class Desktop:
        @staticmethod
        def openUrl(url):
            opened.append(url.toString())
            return True
    monkeypatch.setattr(bridge_module, "QDesktopServices", Desktop)
    windows = []

    def make(fake=None, **kwargs):
        windows.append(Window(qtbot, fake or FakeBackend(), **kwargs))
        return windows[-1]
    yield make
    warnings = [w for each in windows for w in each.warnings]
    for each in windows:
        each.close()
    assert warnings == []
