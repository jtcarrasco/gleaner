"""One window per user: a second launch asks the first to come forward."""
import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from gleaner import paths


def socket_path() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime and paths.MAC:
        # Private to the user, and short: a socket's path may only be 103
        # characters, which a long username would pass in the settings folder.
        return Path(tempfile.gettempdir(), f"{paths.APP_ID}.sock")
    if not runtime:
        return paths.state_dir() / f"{paths.APP_ID}.sock"
    flatpak = os.environ.get("FLATPAK_ID")
    # Each run of a Flatpak has its own runtime dir; only app/<id> is shared.
    folder = Path(runtime, "app", flatpak) if flatpak else Path(runtime)
    return folder / f"{paths.APP_ID}.sock"


class SingleInstance(QObject):
    activated = Signal(str)   # the second launch's activation token, or ""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._accept)

    def claim(self, token: str) -> bool:
        """True if this is the only instance. Otherwise the running one gets
        the token and this process should exit."""
        path = socket_path()
        client = QLocalSocket()
        client.connectToServer(str(path))
        if client.waitForConnected(500):
            client.write(token.encode()[:500] + b"\n")
            client.waitForBytesWritten(500)
            client.disconnectFromServer()
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        QLocalServer.removeServer(str(path))  # left behind by a crash
        self._server.listen(str(path))        # if this fails, just run without it
        return True

    def _accept(self):
        while client := self._server.nextPendingConnection():
            client.readyRead.connect(lambda client=client: self._read(client))
            client.disconnected.connect(client.deleteLater)
            if client.bytesAvailable():
                self._read(client)

    def _read(self, client):
        if client.canReadLine():
            self.activated.emit(client.readLine(512).data().decode("utf-8", "replace").strip())
        elif client.bytesAvailable() > 512:
            client.abort()

    def close(self):
        self._server.close()
