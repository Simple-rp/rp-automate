"""Generic bot: Ctrl+click a slot chosen by the user (no item image needed).

Cycle: X -> Tab -> Ctrl+click on the chosen slot -> Tab -> E
(same sequence as every harvest/sell bot, but the slot is fixed instead of
being found by image).

Console version. The easier way to set it up is the GUI (gui.py / gui.bat),
which uses the same saved settings (config/ctrl-click-position.json).
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from lib.bot_runner import run_bot
from lib.fivem_actions import ActionSettings, run_inventory_cycle
from lib.fivem_window import find_fivem_window
from lib.generic_config import SIDE_LABELS, GenericConfig, load_config, save_config
from lib.position_clicker import (
    GRID_COLUMNS,
    GRID_ROWS,
    PositionClicker,
    cursor_position,
    screen_to_fraction,
)

WINDOW_TITLE_PATTERN = r".*FiveM.*"
DEFAULT_INTERVAL_SECONDS = int(os.getenv("FIVEM_BOT_INTERVAL", "155"))
FAIL_INTERVAL_SECONDS = 15
CAPTURE_COUNTDOWN_SECONDS = 5


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    return input(f"{prompt}{suffix}: ").strip() or default


def ask_yes_no(prompt: str, default: bool) -> bool:
    hint = "O/n" if default else "o/N"
    while True:
        answer = input(f"{prompt} [{hint}]: ").strip().lower()
        if not answer:
            return default
        if answer in {"o", "oui", "y", "yes"}:
            return True
        if answer in {"n", "non", "no"}:
            return False
        print("Reponds o ou n.")


def ask_int(prompt: str, default: int, minimum: int, maximum: int) -> int:
    while True:
        answer = ask(prompt, str(default))
        if answer.isdigit() and minimum <= int(answer) <= maximum:
            return int(answer)
        print(f"Entre un nombre entre {minimum} et {maximum}.")


def ask_side() -> str:
    print("\nCote ou faire le Ctrl+clic :")
    print(f"  1. {SIDE_LABELS['left']}")
    print(f"  2. {SIDE_LABELS['right']}")
    while True:
        answer = ask("Choix", "1")
        if answer in {"1", "g", "gauche", "left"}:
            return "left"
        if answer in {"2", "d", "droite", "right"}:
            return "right"
        print("Entre 1 (gauche) ou 2 (droite).")


def capture_with_mouse() -> tuple[float, float] | None:
    window = find_fivem_window(WINDOW_TITLE_PATTERN)
    if window is None:
        print("Fenetre FiveM introuvable.")
        return None
    print(f"\nOuvre l'inventaire dans FiveM et place la souris sur la case. Capture dans {CAPTURE_COUNTDOWN_SECONDS}s...")
    for remaining in range(CAPTURE_COUNTDOWN_SECONDS, 0, -1):
        print(f"  {remaining}...")
        time.sleep(1)
    fraction = screen_to_fraction(window.handle, cursor_position())
    if not (0.0 <= fraction[0] <= 1.0 and 0.0 <= fraction[1] <= 1.0):
        print("La souris n'etait pas dans la fenetre FiveM.")
        return None
    return fraction


def build_config() -> GenericConfig:
    config = GenericConfig(side=ask_side())
    print(f"\nGrille ({GRID_ROWS}x{GRID_COLUMNS}), numerotee ligne par ligne :")
    for row in range(GRID_ROWS):
        print("  " + " ".join(f"[{row * GRID_COLUMNS + col + 1:>3}]" for col in range(GRID_COLUMNS)))
    total = GRID_ROWS * GRID_COLUMNS
    while True:
        answer = ask("Numero de la case (ou 'm' = capturer avec la souris)", "1").lower()
        if answer == "m":
            fraction = capture_with_mouse()
            if fraction is not None:
                config.slot, config.custom_fraction = None, fraction
                break
        elif answer.isdigit() and 1 <= int(answer) <= total:
            config.slot = int(answer)
            break
        else:
            print(f"Entre un numero entre 1 et {total}, ou 'm'.")
    config.interval_seconds = ask_int("\nIntervalle entre deux cycles (secondes)", DEFAULT_INTERVAL_SECONDS, 5, 3600)
    config.alt_tab = ask_yes_no("Alt+Tab apres chaque cycle ?", True)
    config.sale_confirmation = ask_yes_no("Confirmation de vente (fleche bas + Entree) apres E ?", False)
    return config


def build_settings(config: GenericConfig) -> ActionSettings:
    return ActionSettings(
        open_trunk=True,
        alt_tab_after_action=config.alt_tab,
        send_sale_confirmation=config.sale_confirmation,
        block_user_input=config.block_input,
        pre_find_delay_seconds=1.0,
        find_timeout_seconds=0.0,
    )


def main() -> None:
    print("=== Ctrl+clic sur une case choisie ===")
    print("Sequence: X -> Tab -> Ctrl+clic case -> Tab -> E")

    config = load_config()
    if config is not None:
        print(f"\nDerniere config: {config.describe()}")
        if not ask_yes_no("Reutiliser cette config ?", True):
            config = None
    if config is None:
        config = build_config()
        save_config(config)

    print(f"\nLancement: {config.describe()}\nCtrl+C pour arreter.\n")
    clicker = PositionClicker(fraction=config.fraction, label=config.label)
    settings = build_settings(config)
    run_bot(
        action=lambda window, logger: run_inventory_cycle(window, clicker, settings, logger),
        interval_seconds=config.interval_seconds,
        fail_interval_seconds=FAIL_INTERVAL_SECONDS,
        title_pattern=WINDOW_TITLE_PATTERN,
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nArrete.")
