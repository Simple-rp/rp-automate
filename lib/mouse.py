"""Mouse click helper (no OpenCV dependency, so the GUI .exe stays small)."""

from __future__ import annotations

import ctypes
import time
from typing import Tuple

import win32api
import win32con


def _key_down(vk_code: int) -> None:
    scan = ctypes.windll.user32.MapVirtualKeyW(vk_code, 0)
    win32api.keybd_event(vk_code, scan, 0, 0)


def _key_up(vk_code: int) -> None:
    scan = ctypes.windll.user32.MapVirtualKeyW(vk_code, 0)
    win32api.keybd_event(vk_code, scan, win32con.KEYEVENTF_KEYUP, 0)


def click_at(pos: Tuple[int, int], *, button: str = "left", ctrl_click: bool = False) -> None:
    """Move the cursor to an absolute screen position and click, optionally holding Ctrl."""
    if button not in {"left", "right"}:
        raise ValueError("button must be 'left' or 'right'")
    x, y = map(int, pos)
    win32api.SetCursorPos((x, y))
    time.sleep(0.02)
    if ctrl_click:
        _key_down(win32con.VK_CONTROL)
        time.sleep(0.01)
    down_flag = win32con.MOUSEEVENTF_RIGHTDOWN if button == "right" else win32con.MOUSEEVENTF_LEFTDOWN
    up_flag = win32con.MOUSEEVENTF_RIGHTUP if button == "right" else win32con.MOUSEEVENTF_LEFTUP
    win32api.mouse_event(down_flag, 0, 0, 0, 0)
    time.sleep(0.01)
    win32api.mouse_event(up_flag, 0, 0, 0, 0)
    time.sleep(0.01)
    if ctrl_click:
        _key_up(win32con.VK_CONTROL)
