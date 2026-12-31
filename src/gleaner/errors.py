NO_KEYRING_MESSAGE = ("couldn't save the login: no system keyring is running. Install one "
                      "that provides the Secret Service (e.g. gnome-keyring), then connect again.")
KEYRING_READ_MESSAGE = ("couldn't read the saved login: the system keyring is locked or not "
                        "running. Unlock it, then refresh.")
KEYRING_CLEAR_MESSAGE = ("the saved login is still in the system keyring, which is locked "
                         "or not running. Connecting again will replace it.")
KEYCHAIN_SAVE_MESSAGE = ("couldn't save the login: macOS didn't allow access to the Keychain. "
                         "Connect again and choose Always Allow.")
KEYCHAIN_READ_MESSAGE = "couldn't read the saved login from the Keychain. Unlock it or allow access, then refresh."
KEYCHAIN_CLEAR_MESSAGE = ("the saved login is still in the Keychain, because macOS didn't allow access. "
                          "Connecting again will replace it.")


class FreshRSSError(Exception):
    """A failure with a message that can be shown to the user as it is."""
