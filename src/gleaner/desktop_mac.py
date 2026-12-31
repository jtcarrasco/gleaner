"""Colors and notifications on a Mac."""
ON_MAIN_THREAD = True  # Qt's palette may only be read there


def read_appearance() -> tuple[str, str]:
    return "", ""


def send_notification(count: int, replaces: int) -> int:
    return 0
