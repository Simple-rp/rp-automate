"""Block the user's physical mouse/keyboard while a bot sequence runs.

Why: Windows refuses to hand the foreground to FiveM while the user is busy
clicking somewhere else (e.g. on another monitor), and a click in the middle
of the sequence steals the focus back. While the guard is active, physical
input is swallowed; input injected by the bot itself (keybd_event,
mouse_event) still goes through.

``BlockInput`` would need administrator rights, so this uses low-level hooks
(WH_MOUSE_LL / WH_KEYBOARD_LL) instead, which do not.

Safety:
- key-up and mouse-button-up events are never blocked, so a key the user was
  holding cannot get stuck "down";
- the guard releases itself after ``max_seconds`` whatever happens;
- Ctrl+Alt+Del can never be blocked by Windows design.
"""

from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes
from typing import Callable, Optional

Logger = Optional[Callable[[str], None]]

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
WM_QUIT = 0x0012
WM_TIMER = 0x0113
LLKHF_INJECTED = 0x10
LLMHF_INJECTED = 0x01

# Events let through even when physical, so nothing can stay pressed.
KEY_UP_MESSAGES = {0x0101, 0x0105}  # WM_KEYUP, WM_SYSKEYUP
MOUSE_UP_MESSAGES = {0x0202, 0x0205, 0x0208, 0x020C}  # L/R/M/X button up

LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
_user32.SetWindowsHookExW.restype = wintypes.HHOOK
_user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
_user32.CallNextHookEx.restype = LRESULT
_user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
_user32.UnhookWindowsHookEx.restype = wintypes.BOOL
_user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
_user32.GetMessageW.restype = wintypes.BOOL
_user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.PostThreadMessageW.restype = wintypes.BOOL
_user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
_user32.SetTimer.restype = ctypes.c_size_t
_kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE
_kernel32.GetCurrentThreadId.restype = wintypes.DWORD


def _log(logger: Logger, message: str) -> None:
    if logger is not None:
        logger(message)


class UserInputBlocker:
    """Context manager: ``with UserInputBlocker(): ...`` blocks physical input."""

    def __init__(self, max_seconds: float = 30.0, logger: Logger = None, enabled: bool = True) -> None:
        self.max_seconds = max_seconds
        self.logger = logger
        self.enabled = enabled
        self._thread: Optional[threading.Thread] = None
        self._thread_id = 0
        self._ready = threading.Event()
        self._active = False
        self._blocked_count = 0
        # Keep references: ctypes callbacks must outlive the hooks.
        self._mouse_proc = HOOKPROC(self._on_mouse)
        self._keyboard_proc = HOOKPROC(self._on_keyboard)

    # -- hook callbacks (run on the hook thread, must stay fast) --

    def _on_mouse(self, code: int, wparam: int, lparam: int) -> int:
        if code == 0 and self._active:
            info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            if not info.flags & LLMHF_INJECTED and wparam not in MOUSE_UP_MESSAGES:
                self._blocked_count += 1
                return 1
        return _user32.CallNextHookEx(None, code, wparam, lparam)

    def _on_keyboard(self, code: int, wparam: int, lparam: int) -> int:
        if code == 0 and self._active:
            info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if not info.flags & LLKHF_INJECTED and wparam not in KEY_UP_MESSAGES:
                self._blocked_count += 1
                return 1
        return _user32.CallNextHookEx(None, code, wparam, lparam)

    # -- hook thread --

    def _run(self) -> None:
        self._thread_id = _kernel32.GetCurrentThreadId()
        module = _kernel32.GetModuleHandleW(None)
        mouse_hook = _user32.SetWindowsHookExW(WH_MOUSE_LL, self._mouse_proc, module, 0)
        keyboard_hook = _user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._keyboard_proc, module, 0)
        self._active = bool(mouse_hook or keyboard_hook)
        # Safety net: the timer posts WM_TIMER to this thread's queue.
        _user32.SetTimer(None, 0, int(self.max_seconds * 1000), None)
        started = time.monotonic()
        self._ready.set()
        try:
            msg = wintypes.MSG()
            while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_TIMER and time.monotonic() - started >= self.max_seconds - 0.05:
                    _log(self.logger, f"Blocage souris/clavier relache (securite {self.max_seconds:.0f}s).")
                    break
        finally:
            self._active = False
            if mouse_hook:
                _user32.UnhookWindowsHookEx(mouse_hook)
            if keyboard_hook:
                _user32.UnhookWindowsHookEx(keyboard_hook)

    def __enter__(self) -> "UserInputBlocker":
        if not self.enabled:
            return self
        self._thread = threading.Thread(target=self._run, name="input-blocker", daemon=True)
        self._thread.start()
        self._ready.wait(2.0)
        if self._active:
            _log(self.logger, "Souris/clavier bloques pendant la sequence.")
        else:
            _log(self.logger, "Impossible de bloquer souris/clavier (hooks refuses).")
        return self

    def __exit__(self, *_exc: object) -> None:
        if self._thread is None:
            return
        self._active = False
        if self._thread_id:
            _user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self._thread.join(2.0)
        self._thread = None
        if self._blocked_count:
            _log(self.logger, f"Souris/clavier debloques ({self._blocked_count} action(s) ignoree(s)).")
