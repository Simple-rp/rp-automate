"""Click a fixed inventory slot instead of searching for an item image.

The inventory has two 5x5 grids: the player's on the left, the trunk/chest on
the right. A slot is addressed by side + row + column, and its screen position
is computed from the FiveM client area as *fractions* of its width/height, so
it keeps working if the game resolution changes (measured on 1920x1080).

When the computed position is off (other aspect ratio, other UI), a slot can
also be given as a raw position captured from the mouse, stored relative to
the client area.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

import win32api
import win32gui

from lib.template_clicker import click_at

Logger = Optional[Callable[[str], None]]

GRID_COLUMNS = 5
GRID_ROWS = 5

# Centre of the first slot (row 1, col 1) of each grid, and the step between
# slots, as fractions of the client area. Measured on a 1920x1080 window.
FIRST_SLOT_X = {"left": 341 / 1920, "right": 1131 / 1920}
FIRST_SLOT_Y = 325 / 1080
SLOT_STEP_X = 112.5 / 1920
SLOT_STEP_Y = 115 / 1080


def _log(logger: Logger, message: str) -> None:
    if logger is not None:
        logger(message)


def client_rect(hwnd: int) -> Tuple[int, int, int, int]:
    """Return (left, top, width, height) of the client area in screen coords."""
    _, _, width, height = win32gui.GetClientRect(hwnd)
    left, top = win32gui.ClientToScreen(hwnd, (0, 0))
    return left, top, width, height


def slot_fraction(side: str, row: int, col: int) -> Tuple[float, float]:
    """Return the slot centre as (x, y) fractions of the client area."""
    if side not in FIRST_SLOT_X:
        raise ValueError("side must be 'left' or 'right'")
    if not 1 <= row <= GRID_ROWS or not 1 <= col <= GRID_COLUMNS:
        raise ValueError(f"row/col must be within 1..{GRID_ROWS}/1..{GRID_COLUMNS}")
    x = FIRST_SLOT_X[side] + (col - 1) * SLOT_STEP_X
    y = FIRST_SLOT_Y + (row - 1) * SLOT_STEP_Y
    return x, y


def fraction_to_screen(hwnd: int, fraction: Tuple[float, float]) -> Tuple[int, int]:
    left, top, width, height = client_rect(hwnd)
    return int(round(left + fraction[0] * width)), int(round(top + fraction[1] * height))


def screen_to_fraction(hwnd: int, pos: Tuple[int, int]) -> Tuple[float, float]:
    left, top, width, height = client_rect(hwnd)
    if width <= 0 or height <= 0:
        raise ValueError("FiveM window has an empty client area (minimised?)")
    return (pos[0] - left) / width, (pos[1] - top) / height


def cursor_position() -> Tuple[int, int]:
    x, y = win32api.GetCursorPos()
    return int(x), int(y)


def move_cursor(pos: Tuple[int, int]) -> None:
    win32api.SetCursorPos((int(pos[0]), int(pos[1])))


@dataclass
class PositionClicker:
    """Drop-in replacement for the template clickers: always clicks one slot."""

    fraction: Tuple[float, float]
    label: str = "slot"
    ctrl_click: bool = True

    def find_and_click(
        self,
        hwnd: int,
        logger: Logger = None,
        *,
        button: str = "left",
        **_ignored: object,
    ) -> bool:
        try:
            pos = fraction_to_screen(hwnd, self.fraction)
        except Exception as exc:  # pragma: no cover - defensive logging
            _log(logger, f"Could not compute slot position: {exc!r}")
            return False
        click_at(pos, button=button, ctrl_click=self.ctrl_click)
        prefix = "Ctrl+clicked" if self.ctrl_click else "Clicked"
        _log(logger, f"{prefix} {self.label} at {pos}.")
        time.sleep(0.05)
        return True
