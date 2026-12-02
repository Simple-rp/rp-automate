"""Where files live, from source or from the one-file .exe (PyInstaller).

- resource_dir(): read-only files shipped with the app (icons, sounds).
  From the .exe they are unpacked to a temporary folder (sys._MEIPASS).
- data_dir(): files the app writes next to itself (debug captures).
  From the .exe this is the folder of the .exe itself, never the temp folder,
  which is deleted when the app closes.
- settings_dir(): user settings, in %APPDATA%\\FiveClickBot.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> Path:
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return PROJECT_ROOT


def data_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return PROJECT_ROOT


def settings_dir() -> Path:
    """Per-user settings folder: %APPDATA%\\FiveClickBot (same for source and .exe)."""
    from lib.app_info import APP_NAME

    base = os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / APP_NAME
