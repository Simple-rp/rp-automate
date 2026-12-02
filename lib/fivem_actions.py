"""Reusable FiveM action sequences."""

from __future__ import annotations

import time

import win32api
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Optional

if TYPE_CHECKING:  # type hints only: keeps pywinauto out of the .exe
    from pywinauto.base_wrapper import BaseWrapper

    from lib.template_clicker import TemplateClicker

from lib.debug_capture import save_debug_screenshot
from lib.fivem_window import focus_window
from lib.input_guard import UserInputBlocker
from lib.keystrokes import (
    press_alt_tab,
    press_down,
    press_e,
    press_enter,
    press_g,
    press_tab,
    press_x,
)

Logger = Optional[Callable[[str], None]]
PostCycleHook = Optional[Callable[["BaseWrapper", Logger], None]]


@dataclass
class ActionSettings:
    open_trunk: bool = True
    alt_tab_after_action: bool = False
    send_sale_confirmation: bool = False
    x_delay_seconds: float = 0.2
    open_trunk_delay_seconds: float = 0.5
    pre_find_delay_seconds: float = 0.75
    find_timeout_seconds: float = 2.0
    find_poll_seconds: float = 0.2
    per_template_timeout_seconds: float = 0.0
    per_template_poll_seconds: float = 0.05
    post_find_delay_seconds: float = 0.75
    post_tab_delay_seconds: float = 0.5
    post_e_delay_seconds: float = 0.4
    post_down_delay_seconds: float = 0.5
    close_trunk_delay_seconds: float = 1.0
    alt_tab_delay_seconds: float = 0.2
    # Swallow the user's physical mouse/keyboard during the whole cycle, so a
    # click on another monitor cannot steal the focus from FiveM.
    block_user_input: bool = True
    block_user_input_max_seconds: float = 30.0
    # Pause between the cycle start (beep) and the focus attempt.
    pre_focus_delay_seconds: float = 0.4
    # Put the mouse back where the user left it once the cycle is over.
    restore_cursor: bool = True


def run_inventory_cycle(
    window: BaseWrapper,
    clicker: TemplateClicker,
    settings: ActionSettings,
    logger: Logger = None,
    post_cycle_hook: PostCycleHook = None,
) -> bool:
    """Focus FiveM, open inventory, click item, and close with optional extras."""
    time.sleep(max(0.0, settings.pre_focus_delay_seconds))
    with UserInputBlocker(
        max_seconds=settings.block_user_input_max_seconds,
        logger=logger,
        enabled=settings.block_user_input,
    ):
        saved_cursor = _cursor_position() if settings.restore_cursor else None
        try:
            return _run_inventory_cycle_body(window, clicker, settings, logger, post_cycle_hook)
        finally:
            # Still inside the input block, after the Alt+Tab: the user gets
            # the mouse back exactly where it was before the beep.
            if saved_cursor is not None:
                _restore_cursor(saved_cursor, logger)


def _cursor_position() -> Optional[tuple[int, int]]:
    try:
        x, y = win32api.GetCursorPos()
        return int(x), int(y)
    except Exception:
        return None


def _restore_cursor(pos: tuple[int, int], logger: Logger) -> None:
    try:
        time.sleep(0.05)
        win32api.SetCursorPos(pos)
        if logger is not None:
            logger(f"Mouse restored to {pos}.")
    except Exception as exc:  # pragma: no cover - defensive logging
        if logger is not None:
            logger(f"Could not restore mouse position: {exc!r}")


def _run_inventory_cycle_body(
    window: BaseWrapper,
    clicker: TemplateClicker,
    settings: ActionSettings,
    logger: Logger,
    post_cycle_hook: PostCycleHook,
) -> bool:
    if not focus_window(window, logger):
        return False

    press_x(logger)
    time.sleep(settings.x_delay_seconds)

    if not settings.open_trunk:
        press_g(logger)
        time.sleep(settings.open_trunk_delay_seconds)

    press_tab(logger)
    time.sleep(settings.pre_find_delay_seconds)

    deadline = time.time() + max(0.0, settings.find_timeout_seconds)
    item_found = False
    while True:
        item_found = clicker.find_and_click(
            window.handle,
            logger,
            log_not_found=False,
            per_template_timeout_seconds=settings.per_template_timeout_seconds,
            per_template_poll_seconds=settings.per_template_poll_seconds,
        )
        if item_found:
            break
        if time.time() >= deadline:
            if logger is not None:
                logger(f"Item not found on screen after {settings.find_timeout_seconds:.1f}s.")
            # Taken here, before the tab below closes the inventory again -
            # the screen we failed to match against is the whole point.
            save_debug_screenshot("item-not-found", logger)
            break
        time.sleep(max(0.01, settings.find_poll_seconds))

    time.sleep(settings.post_find_delay_seconds)
    press_tab(logger)
    time.sleep(settings.post_tab_delay_seconds)

    if post_cycle_hook is not None:
        post_cycle_hook(window, logger)

    press_e(logger)

    if settings.send_sale_confirmation:
        time.sleep(settings.post_e_delay_seconds)
        press_down(logger)
        time.sleep(settings.post_down_delay_seconds)
        press_enter(logger)

    if not settings.open_trunk:
        time.sleep(settings.close_trunk_delay_seconds)
        press_g(logger)

    if settings.alt_tab_after_action:
        time.sleep(settings.alt_tab_delay_seconds)
        press_alt_tab(logger)

    return item_found
