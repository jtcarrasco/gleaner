import os
from pathlib import Path

APP_ID = "com.jtcarrasco.Gleaner"


def _xdg_dir(variable: str, fallback: str) -> Path:
    # The XDG spec says to ignore relative values.
    value = os.environ.get(variable, "")
    base = Path(value) if os.path.isabs(value) else Path.home() / fallback
    return base / APP_ID


def config_dir() -> Path:
    return _xdg_dir("XDG_CONFIG_HOME", ".config")


def state_dir() -> Path:
    return _xdg_dir("XDG_STATE_HOME", ".local/state")
