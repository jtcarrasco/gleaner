"""The login token lives in the system's keyring and nowhere else: the Secret
Service on Linux, the Keychain on a Mac. The backend is named explicitly:
keyring's automatic choice can fall back to a plaintext file when such a
backend is installed."""
from keyring.errors import PasswordDeleteError

from gleaner import errors, paths
from gleaner.errors import FreshRSSError
from gleaner.paths import APP_ID

_ACCOUNT = "token"

# A Mac may ask the user each time the Keychain is read, so there it's read
# once, and a refusal stands until the user tries again. backend.py's session
# lock keeps two loads from asking at the same time.
_known = None
_refused = False


def forget_refusal() -> None:
    global _refused
    _refused = False


def _keyring():
    if paths.MAC:
        from keyring.backends import macOS
        return macOS.Keyring()
    from keyring.backends import SecretService
    return SecretService.Keyring()


# The keyring can fail with its own errors, SecretStorage's or D-Bus ones
# depending on what is missing, so each call treats any of them the same.

def store_token(token: str) -> None:
    global _known, _refused
    _known, _refused = None, False
    try:
        _keyring().set_password(APP_ID, _ACCOUNT, token)
        if paths.MAC:
            _known = token
    except Exception as exc:
        raise FreshRSSError(errors.KEYCHAIN_SAVE_MESSAGE if paths.MAC else errors.NO_KEYRING_MESSAGE) from exc


def load_token() -> str | None:
    global _known, _refused
    if _known:
        return _known
    if _refused:
        raise FreshRSSError(errors.KEYCHAIN_READ_MESSAGE)
    try:
        token = _keyring().get_password(APP_ID, _ACCOUNT) or None
        if paths.MAC:
            _known = token
        return token
    except Exception as exc:
        _refused = paths.MAC
        raise FreshRSSError(errors.KEYCHAIN_READ_MESSAGE if paths.MAC else errors.KEYRING_READ_MESSAGE) from exc


def clear_token() -> None:
    global _known, _refused
    _known, _refused = None, False
    try:
        keyring = _keyring()
        try:
            keyring.delete_password(APP_ID, _ACCOUNT)
        except PasswordDeleteError:
            # Usually nothing was stored, but a Mac says the same when it refuses.
            if keyring.get_password(APP_ID, _ACCOUNT):
                raise
    except Exception as exc:
        raise FreshRSSError(errors.KEYCHAIN_CLEAR_MESSAGE if paths.MAC else errors.KEYRING_CLEAR_MESSAGE) from exc
