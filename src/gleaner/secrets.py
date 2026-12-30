"""The login token lives in the desktop's keyring (Secret Service) and nowhere
else. The backend is named explicitly: keyring's automatic choice can fall
back to a plaintext file when such a backend is installed."""
from keyring.backends import SecretService
from keyring.errors import PasswordDeleteError

from gleaner.errors import KEYRING_READ_MESSAGE, NO_KEYRING_MESSAGE, FreshRSSError
from gleaner.paths import APP_ID

_ACCOUNT = "token"


def _keyring():
    return SecretService.Keyring()


# The keyring can fail with its own errors, SecretStorage's or D-Bus ones
# depending on what is missing, so each call treats any of them the same.

def store_token(token: str) -> None:
    try:
        _keyring().set_password(APP_ID, _ACCOUNT, token)
    except Exception as exc:
        raise FreshRSSError(NO_KEYRING_MESSAGE) from exc


def load_token() -> str | None:
    try:
        return _keyring().get_password(APP_ID, _ACCOUNT) or None
    except Exception as exc:
        raise FreshRSSError(KEYRING_READ_MESSAGE) from exc


def clear_token() -> None:
    try:
        _keyring().delete_password(APP_ID, _ACCOUNT)
    except PasswordDeleteError:
        pass  # nothing was stored
    except Exception as exc:
        raise FreshRSSError("the saved login is still in the system keyring, which is locked "
                            "or not running. Connecting again will replace it.") from exc
