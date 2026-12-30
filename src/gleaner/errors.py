NO_KEYRING_MESSAGE = ("couldn't save the login: no system keyring is running. Install one "
                      "that provides the Secret Service (e.g. gnome-keyring), then connect again.")
KEYRING_READ_MESSAGE = ("couldn't read the saved login: the system keyring is locked or not "
                        "running. Unlock it, then refresh.")


class FreshRSSError(Exception):
    """A failure with a message that can be shown to the user as it is."""
