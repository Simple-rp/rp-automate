"""GUI for the generic Ctrl+click bot.

Cycle: X -> Tab -> Ctrl+click on the chosen slot -> Tab -> E

Set the side, click the slot in the grid (or capture it with the mouse), set
the options, then "Tester 1 cycle" or "Démarrer". Settings are saved on every
change in config/ctrl-click-position.json (shared with the console script).
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import queue
import random
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from typing import Callable

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from lib.app_info import APP_ID, APP_NAME, APP_VERSION
from lib.app_paths import resource_dir
from lib.bot_runner import play_iteration_sound
from lib.fivem_actions import ActionSettings, run_inventory_cycle
from lib.fivem_window import find_fivem_window, focus_window
from lib.generic_config import GenericConfig, load_config, save_config
from lib.input_guard import UserInputBlocker
from lib.keystrokes import press_tab
from lib.position_clicker import (
    GRID_COLUMNS,
    GRID_ROWS,
    PositionClicker,
    cursor_position,
    fraction_to_screen,
    move_cursor,
    screen_to_fraction,
)

WINDOW_TITLE_PATTERN = r".*FiveM.*"
FAIL_INTERVAL_SECONDS = 15
MAX_FAILURES = 5
RANDOM_RANGE = (-2.0, 4.0)
CAPTURE_COUNTDOWN_SECONDS = 5
PREVIEW_SECONDS = 3.0
CORNER_RADIUS = 16
ICON_DIR = resource_dir() / "assets/icon"

# Win32 constants for the borderless window
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_MINIMIZEBOX = 0x00020000
WS_SYSMENU = 0x00080000
WS_EX_APPWINDOW = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080
SW_MINIMIZE = 6
WINDOW_WIDTH, WINDOW_HEIGHT = 900, 790
WM_SETICON = 0x0080
ICON_SMALL, ICON_BIG = 0, 1
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
SM_CXICON, SM_CYICON, SM_CXSMICON, SM_CYSMICON = 11, 12, 49, 50


# Palette
BG = "#14161b"
CARD = "#1d2027"
CARD_BORDER = "#2a2e37"
SLOT = "#262a33"
SLOT_HOVER = "#313642"
TEXT = "#e7e9ee"
MUTED = "#8a92a3"
ACCENT = "#4f8cff"
ACCENT_HOVER = "#6a9eff"
SUCCESS = "#2fa36b"
SUCCESS_HOVER = "#38b97a"
DANGER = "#e0574f"
DANGER_HOVER = "#ea6c65"
NEUTRAL = "#2c313b"
NEUTRAL_HOVER = "#373d49"

FONT = ("Segoe UI", 10)
FONT_BOLD = ("Segoe UI Semibold", 10)
FONT_TITLE = ("Segoe UI Semibold", 15)
FONT_SECTION = ("Segoe UI Semibold", 11)
FONT_SMALL = ("Segoe UI", 9)
FONT_MONO = ("Consolas", 9)


class FlatButton(tk.Label):
    """Label-based button: tk.Button ignores colours on Windows."""

    def __init__(self, parent, text: str, command: Callable[[], None], *, bg: str, hover: str,
                 fg: str = TEXT, font=FONT_BOLD, padx: int = 14, pady: int = 8, **kwargs) -> None:
        super().__init__(parent, text=text, bg=bg, fg=fg, font=font, padx=padx, pady=pady,
                         cursor="hand2", **kwargs)
        self._command = command
        self._bg, self._hover = bg, hover
        self._enabled = True
        self.bind("<Enter>", lambda _e: self._enabled and self.configure(bg=self._hover))
        self.bind("<Leave>", lambda _e: self.configure(bg=self._bg if self._enabled else NEUTRAL))
        self.bind("<Button-1>", lambda _e: self._enabled and self._command())

    def set_colors(self, bg: str, hover: str) -> None:
        self._bg, self._hover = bg, hover
        if self._enabled:
            self.configure(bg=bg)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.configure(bg=self._bg if enabled else NEUTRAL, fg=TEXT if enabled else MUTED,
                       cursor="hand2" if enabled else "arrow")


def card(parent, title: str, subtitle: str = "") -> tk.Frame:
    outer = tk.Frame(parent, bg=CARD, highlightbackground=CARD_BORDER, highlightthickness=1)
    header = tk.Frame(outer, bg=CARD)
    header.pack(fill=tk.X, padx=16, pady=(14, 8))
    tk.Label(header, text=title, bg=CARD, fg=TEXT, font=FONT_SECTION).pack(side=tk.LEFT)
    if subtitle:
        tk.Label(header, text=subtitle, bg=CARD, fg=MUTED, font=FONT_SMALL).pack(side=tk.RIGHT)
    body = tk.Frame(outer, bg=CARD)
    body.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 16))
    outer.body = body  # type: ignore[attr-defined]
    return outer


class GenericBotApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.config = load_config() or GenericConfig()
        self.logs: queue.Queue[str] = queue.Queue()
        self.stop_event = threading.Event()
        self.worker: threading.Thread | None = None
        self.mode = "idle"  # idle | running | busy
        self.next_cycle_at: float | None = None
        self.iteration = 0

        root.title(APP_NAME)
        self._set_icon()
        root.configure(bg=BG)
        # Centred on the primary screen; no native frame (custom header instead).
        x = max(0, (root.winfo_screenwidth() - WINDOW_WIDTH) // 2)
        y = max(0, (root.winfo_screenheight() - WINDOW_HEIGHT) // 2)
        root.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}+{x}+{y}")
        root.overrideredirect(True)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self._build()
        self._refresh_all()
        self.root.after(100, self._tick)
        self.root.after(10, self._apply_window_chrome)

    # ------------------------------------------------------------------ layout

    def _build(self) -> None:
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill=tk.X)
        header = tk.Frame(top, bg=BG)
        header.pack(fill=tk.X, padx=(20, 8), pady=(8, 4))
        drag_widgets = []
        logo_path = ICON_DIR / "icon-32.png"
        if logo_path.exists():
            self._logo = tk.PhotoImage(file=str(logo_path))
            logo = tk.Label(header, image=self._logo, bg=BG)
            logo.pack(side=tk.LEFT, pady=(10, 0), padx=(0, 10))
            drag_widgets.append(logo)
        title = tk.Label(header, text=APP_NAME, bg=BG, fg=TEXT, font=FONT_TITLE)
        title.pack(side=tk.LEFT, pady=(10, 0))
        tag = tk.Label(header, text=f"Ctrl+clic générique · v{APP_VERSION}", bg=BG, fg=MUTED, font=FONT)
        tag.pack(side=tk.LEFT, pady=(14, 0), padx=(10, 0))
        drag_widgets.append(tag)
        close_btn = FlatButton(header, "✕", self.on_close, bg=BG, hover=DANGER, font=FONT, padx=12, pady=4)
        close_btn.pack(side=tk.RIGHT, anchor=tk.N)
        min_btn = FlatButton(header, "—", self.minimize, bg=BG, hover=NEUTRAL_HOVER, font=FONT, padx=12, pady=4)
        min_btn.pack(side=tk.RIGHT, anchor=tk.N)
        self.status = tk.Label(header, text="", bg=NEUTRAL, fg=TEXT, font=FONT_BOLD, padx=12, pady=4)
        self.status.pack(side=tk.RIGHT, padx=(0, 12), pady=(10, 0))
        subtitle = tk.Label(top, text="Séquence :  X  →  Tab  →  Ctrl+clic sur la case  →  Tab  →  E",
                            bg=BG, fg=MUTED, font=FONT)
        subtitle.pack(anchor=tk.W, padx=20, pady=(0, 12))
        # The whole top band moves the window (everything but the ✕ / — buttons).
        for widget in (top, header, title, subtitle, self.status, *drag_widgets):
            widget.configure(cursor="fleur")
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)
            widget.bind("<ButtonRelease-1>", self._end_drag)

        log_card = card(self.root, "Journal")
        log_card.pack(side=tk.BOTTOM, fill=tk.X, padx=20, pady=(10, 20))
        self.log = tk.Text(log_card.body, height=8, bg=BG, fg=MUTED, font=FONT_MONO, relief=tk.FLAT,
                           wrap=tk.WORD, state=tk.DISABLED, highlightthickness=0, padx=8, pady=6)
        self.log.pack(fill=tk.BOTH, expand=True)

        content = tk.Frame(self.root, bg=BG)
        content.pack(fill=tk.BOTH, expand=True, padx=20)
        content.columnconfigure(0, weight=3, uniform="col")
        content.columnconfigure(1, weight=2, uniform="col")
        content.rowconfigure(0, weight=1)

        self._build_slot_card(content).grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        right = tk.Frame(content, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")
        self._build_options_card(right).pack(fill=tk.X)
        self._build_actions_card(right).pack(fill=tk.BOTH, expand=True, pady=(10, 0))

    def _build_slot_card(self, parent) -> tk.Frame:
        frame = card(parent, "1. Côté et case", "clique sur la case à vider")
        body = frame.body

        segment = tk.Frame(body, bg=SLOT)
        segment.pack(fill=tk.X, pady=(0, 14))
        self.side_buttons: dict[str, FlatButton] = {}
        for side, text in (("left", "Gauche · inventaire"), ("right", "Droite · coffre")):
            btn = FlatButton(segment, text, lambda s=side: self.set_side(s), bg=SLOT, hover=SLOT_HOVER)
            btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2, pady=2)
            self.side_buttons[side] = btn

        grid = tk.Frame(body, bg=CARD)
        grid.pack()
        self.slot_cells: dict[int, tk.Label] = {}
        for row in range(GRID_ROWS):
            for col in range(GRID_COLUMNS):
                number = row * GRID_COLUMNS + col + 1
                cell = tk.Label(grid, text=str(number), width=6, height=2, bg=SLOT, fg=MUTED,
                                font=FONT_BOLD, cursor="hand2")
                cell.grid(row=row, column=col, padx=3, pady=3)
                cell.bind("<Button-1>", lambda _e, n=number: self.set_slot(n))
                cell.bind("<Enter>", lambda _e, n=number: self._hover_cell(n, True))
                cell.bind("<Leave>", lambda _e, n=number: self._hover_cell(n, False))
                self.slot_cells[number] = cell

        self.selection_label = tk.Label(body, text="", bg=CARD, fg=TEXT, font=FONT)
        self.selection_label.pack(pady=(12, 8))

        self.capture_btn = FlatButton(body, "Capturer la position avec la souris", self.capture_position,
                                      bg=NEUTRAL, hover=NEUTRAL_HOVER, font=FONT)
        self.capture_btn.pack(fill=tk.X)
        tk.Label(body, text="Si la case tombe à côté (autre résolution) : 5 s pour placer la souris dans FiveM.",
                 bg=CARD, fg=MUTED, font=FONT_SMALL, wraplength=420, justify=tk.LEFT).pack(anchor=tk.W, pady=(6, 0))
        return frame

    def _build_options_card(self, parent) -> tk.Frame:
        frame = card(parent, "2. Options")
        body = frame.body

        row = tk.Frame(body, bg=CARD)
        row.pack(fill=tk.X, pady=(0, 10))
        tk.Label(row, text="Intervalle entre cycles", bg=CARD, fg=TEXT, font=FONT).pack(side=tk.LEFT)
        tk.Label(row, text="s", bg=CARD, fg=MUTED, font=FONT).pack(side=tk.RIGHT)
        self.interval_var = tk.StringVar(value=str(self.config.interval_seconds))
        self.interval_var.trace_add("write", lambda *_: self._on_interval_change())
        spin = tk.Spinbox(row, from_=5, to=3600, increment=5, width=6, textvariable=self.interval_var,
                          bg=SLOT, fg=TEXT, buttonbackground=NEUTRAL, insertbackground=TEXT, relief=tk.FLAT,
                          font=FONT, justify=tk.CENTER, highlightthickness=1, highlightbackground=CARD_BORDER,
                          highlightcolor=ACCENT)
        spin.pack(side=tk.RIGHT, padx=(0, 4))

        self.alt_tab_var = tk.BooleanVar(value=self.config.alt_tab)
        self.sale_var = tk.BooleanVar(value=self.config.sale_confirmation)
        self.block_var = tk.BooleanVar(value=self.config.block_input)
        for text, var in (("Alt+Tab après chaque cycle", self.alt_tab_var),
                          ("Confirmation vente (flèche bas + Entrée)", self.sale_var),
                          ("Bloquer souris/clavier pendant la séquence", self.block_var)):
            tk.Checkbutton(body, text=text, variable=var, command=self._on_options_change, bg=CARD, fg=TEXT,
                           activebackground=CARD, activeforeground=TEXT, selectcolor=SLOT, font=FONT,
                           anchor=tk.W, highlightthickness=0, bd=0).pack(fill=tk.X, pady=2)
        return frame

    def _build_actions_card(self, parent) -> tk.Frame:
        frame = card(parent, "3. Lancer")
        body = frame.body

        self.test_btn = FlatButton(body, "Tester 1 cycle", self.test_cycle, bg=ACCENT, hover=ACCENT_HOVER)
        self.test_btn.pack(fill=tk.X)
        self.preview_btn = FlatButton(body, "Voir la position (sans clic)", self.preview_position,
                                      bg=NEUTRAL, hover=NEUTRAL_HOVER, font=FONT)
        self.preview_btn.pack(fill=tk.X, pady=(8, 0))
        self.run_btn = FlatButton(body, "Démarrer", self.toggle_run, bg=SUCCESS, hover=SUCCESS_HOVER, pady=12)
        self.run_btn.pack(fill=tk.X, side=tk.BOTTOM)
        self.countdown = tk.Label(body, text="", bg=CARD, fg=MUTED, font=FONT_SMALL)
        self.countdown.pack(side=tk.BOTTOM, pady=(0, 6))
        return frame

    # ------------------------------------------------------------------ config

    def set_side(self, side: str) -> None:
        self.config.side = side
        if self.config.slot is None:
            self.config.slot = 1
        self._save()
        self._refresh_all()

    def set_slot(self, number: int) -> None:
        self.config.slot = number
        self.config.custom_fraction = None
        self._save()
        self._refresh_all()

    def _on_interval_change(self) -> None:
        value = self.interval_var.get().strip()
        if value.isdigit() and 5 <= int(value) <= 3600:
            self.config.interval_seconds = int(value)
            self._save()

    def _on_options_change(self) -> None:
        self.config.alt_tab = self.alt_tab_var.get()
        self.config.sale_confirmation = self.sale_var.get()
        self.config.block_input = self.block_var.get()
        self._save()

    def _save(self) -> None:
        try:
            save_config(self.config)
        except OSError as exc:
            self._log(f"Config non sauvegardee: {exc}")

    def _hover_cell(self, number: int, inside: bool) -> None:
        if number != self.config.slot:
            self.slot_cells[number].configure(bg=SLOT_HOVER if inside else SLOT)

    def _refresh_all(self) -> None:
        for side, btn in self.side_buttons.items():
            if side == self.config.side:
                btn.set_colors(ACCENT, ACCENT_HOVER)
            else:
                btn.set_colors(SLOT, SLOT_HOVER)
        for number, cell in self.slot_cells.items():
            selected = number == self.config.slot
            cell.configure(bg=ACCENT if selected else SLOT, fg=TEXT if selected else MUTED)
        if self.config.slot is None and self.config.custom_fraction is not None:
            fx, fy = self.config.custom_fraction
            text = f"Position capturée  ({fx * 100:.1f} % , {fy * 100:.1f} % de la fenêtre)"
        else:
            text = self.config.label.capitalize()
        self.selection_label.configure(text=text)

        busy = self.mode != "idle"
        for btn in (self.test_btn, self.preview_btn, self.capture_btn):
            btn.set_enabled(not busy)
        if self.mode == "running":
            self.run_btn.configure(text="Arrêter")
            self.run_btn.set_colors(DANGER, DANGER_HOVER)
            self.run_btn.set_enabled(True)
            self.status.configure(text="● En cours", bg=SUCCESS)
        else:
            self.run_btn.configure(text="Démarrer")
            self.run_btn.set_colors(SUCCESS, SUCCESS_HOVER)
            self.run_btn.set_enabled(self.mode == "idle")
            self.status.configure(text="● Test..." if busy else "● Arrêté", bg=ACCENT if busy else NEUTRAL)

    # ------------------------------------------------------------------ actions

    def _settings(self) -> ActionSettings:
        return ActionSettings(
            open_trunk=True,
            alt_tab_after_action=self.config.alt_tab,
            send_sale_confirmation=self.config.sale_confirmation,
            block_user_input=self.config.block_input,
            pre_find_delay_seconds=1.0,
            find_timeout_seconds=0.0,
        )

    def _run_cycle(self) -> bool:
        window = find_fivem_window(WINDOW_TITLE_PATTERN, self._log)
        if window is None:
            self._log("Fenetre FiveM introuvable.")
            return False
        clicker = PositionClicker(fraction=self.config.fraction, label=self.config.label)
        play_iteration_sound()
        return run_inventory_cycle(window, clicker, self._settings(), self._log)

    def _start_worker(self, mode: str, target: Callable[[], None]) -> None:
        if self.mode != "idle":
            return
        self.mode = mode
        self._refresh_all()

        def wrapper() -> None:
            try:
                target()
            except Exception as exc:  # keep the GUI alive whatever happens
                self._log(f"Erreur: {exc!r}")
            finally:
                self.root.after(0, self._worker_done)

        self.worker = threading.Thread(target=wrapper, daemon=True)
        self.worker.start()

    def _worker_done(self) -> None:
        self.mode = "idle"
        self.next_cycle_at = None
        self.worker = None
        self._refresh_all()

    def test_cycle(self) -> None:
        def job() -> None:
            self._log(f"Test : {self.config.label}")
            ok = self._run_cycle()
            self._log("Test termine." if ok else "Test echoue.")

        self._start_worker("busy", job)

    def preview_position(self) -> None:
        def job() -> None:
            window = find_fivem_window(WINDOW_TITLE_PATTERN)
            if window is None:
                self._log("Fenetre FiveM introuvable.")
                return
            with UserInputBlocker(logger=self._log, enabled=self.config.block_input):
                if not focus_window(window, self._log):
                    self._log("Impossible de mettre FiveM au premier plan.")
                    return
                press_tab()
                time.sleep(0.8)
                pos = fraction_to_screen(window.handle, self.config.fraction)
                move_cursor(pos)
                self._log(f"Souris placee sur la case pendant {PREVIEW_SECONDS:.0f}s (aucun clic).")
                time.sleep(PREVIEW_SECONDS)
                press_tab()

        self._start_worker("busy", job)

    def capture_position(self) -> None:
        def job() -> None:
            for remaining in range(CAPTURE_COUNTDOWN_SECONDS, 0, -1):
                self.root.after(0, lambda r=remaining: self.capture_btn.configure(
                    text=f"Place la souris sur la case dans FiveM...  {r}"))
                time.sleep(1)
            self.root.after(0, lambda: self.capture_btn.configure(text="Capturer la position avec la souris"))
            window = find_fivem_window(WINDOW_TITLE_PATTERN)
            if window is None:
                self._log("Fenetre FiveM introuvable.")
                return
            fraction = screen_to_fraction(window.handle, cursor_position())
            if not (0.0 <= fraction[0] <= 1.0 and 0.0 <= fraction[1] <= 1.0):
                self._log("La souris n'etait pas dans la fenetre FiveM : capture annulee.")
                return

            def apply() -> None:
                self.config.slot = None
                self.config.custom_fraction = fraction
                self._save()
                self._refresh_all()

            self.root.after(0, apply)
            self._log("Position capturee.")

        self._log(f"Capture dans {CAPTURE_COUNTDOWN_SECONDS}s : ouvre l'inventaire et place la souris sur la case.")
        self._start_worker("busy", job)

    def toggle_run(self) -> None:
        if self.mode == "running":
            self._log("Arret demande.")
            self.stop_event.set()
            return
        self.stop_event.clear()
        self.iteration = 0
        self._start_worker("running", self._bot_loop)

    def _bot_loop(self) -> None:
        self._log(f"Demarrage : {self.config.describe()}")
        failures = 0
        while not self.stop_event.is_set():
            self.iteration += 1
            self._log(f"Cycle {self.iteration}...")
            ok = self._run_cycle()
            if ok:
                failures = 0
            else:
                failures += 1
                self._log(f"Echec ({failures}/{MAX_FAILURES}).")
                if failures >= MAX_FAILURES:
                    self._log("Trop d'echecs d'affilee : arret.")
                    break
            base = self.config.interval_seconds if ok else FAIL_INTERVAL_SECONDS
            wait = max(0.0, base + random.uniform(*RANDOM_RANGE))
            self.next_cycle_at = time.time() + wait
            self.stop_event.wait(wait)
        self._log("Bot arrete.")

    # ------------------------------------------------------------------ log / loop

    def _log(self, message: str) -> None:
        self.logs.put(f"[{datetime.now():%H:%M:%S}] {message}")

    def _tick(self) -> None:
        lines = []
        while not self.logs.empty():
            lines.append(self.logs.get_nowait())
        if lines:
            self.log.configure(state=tk.NORMAL)
            self.log.insert(tk.END, "\n".join(lines) + "\n")
            # keep the journal short
            if int(self.log.index("end-1c").split(".")[0]) > 500:
                self.log.delete("1.0", "100.0")
            self.log.see(tk.END)
            self.log.configure(state=tk.DISABLED)

        if self.mode == "running" and self.next_cycle_at is not None:
            remaining = max(0, int(self.next_cycle_at - time.time()))
            self.countdown.configure(text=f"Cycle {self.iteration} fait · prochain dans {remaining}s")
        elif self.mode == "running":
            self.countdown.configure(text="Cycle en cours...")
        else:
            self.countdown.configure(text="")
        self.root.after(250, self._tick)

    # ------------------------------------------------------------------ window chrome

    def _set_icon(self) -> None:
        """Window icon for Tk (fallback); the crisp taskbar one is set in _apply_native_icon."""
        try:
            ico = ICON_DIR / "icon.ico"
            if ico.exists():
                self.root.iconbitmap(default=str(ico))
        except Exception as exc:
            self._log(f"Icone non chargee: {exc!r}")

    def _apply_native_icon(self) -> None:
        """Let Windows pick the exact-size frames from icon.ico.

        Tk builds the taskbar icon by scaling a single image itself, which
        is what made it blurry. LoadImage at the size the system asks for
        (it depends on display scaling) picks the matching frame instead.
        """
        ico = ICON_DIR / "icon.ico"
        if not ico.exists():
            return
        try:
            user32 = ctypes.windll.user32
            user32.LoadImageW.restype = ctypes.c_void_p
            user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint,
                                          ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
            hwnd = self._hwnd()
            for which, metric_x, metric_y in ((ICON_BIG, SM_CXICON, SM_CYICON), (ICON_SMALL, SM_CXSMICON, SM_CYSMICON)):
                cx, cy = user32.GetSystemMetrics(metric_x), user32.GetSystemMetrics(metric_y)
                handle = user32.LoadImageW(None, str(ico), IMAGE_ICON, cx, cy, LR_LOADFROMFILE)
                if handle:
                    user32.SendMessageW(hwnd, WM_SETICON, which, handle)
        except Exception as exc:
            self._log(f"Icone barre des taches non appliquee: {exc!r}")

    def _hwnd(self) -> int:
        return ctypes.windll.user32.GetParent(self.root.winfo_id())

    def _apply_window_chrome(self) -> None:
        """Borderless window (Tk overrideredirect) that keeps its taskbar button.

        overrideredirect windows get no taskbar entry by default: flag the
        window as an app window, then hide/show it once so the taskbar picks
        the change up. WS_MINIMIZEBOX lets it be minimised and restored from
        the taskbar.
        """
        try:
            user32 = ctypes.windll.user32
            hwnd = self._hwnd()
            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, (ex_style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW)
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            user32.SetWindowLongW(hwnd, GWL_STYLE, style | WS_MINIMIZEBOX | WS_SYSMENU)
            self._apply_round_corners()
            self._apply_native_icon()
            self.root.withdraw()
            self.root.after(10, self.root.deiconify)
        except Exception as exc:
            self._log(f"Fenetre sans bordure non appliquee: {exc!r}")

    def _apply_round_corners(self) -> None:
        try:
            hwnd = self._hwnd()
            rect = ctypes.wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
            width, height = rect.right - rect.left, rect.bottom - rect.top
            if (width, height) == getattr(self, "_region_size", None):
                return
            self._region_size = (width, height)
            diameter = CORNER_RADIUS * 2
            region = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, width + 1, height + 1, diameter, diameter)
            # The window owns the region afterwards: it must not be deleted here.
            ctypes.windll.user32.SetWindowRgn(hwnd, region, True)
        except Exception:
            pass

    # Drag in pure Tk. The native way (SendMessage WM_NCLBUTTONDOWN) runs the
    # Windows move loop inside a ctypes call, which re-enters Tk/Python
    # without the GIL and kills the interpreter.
    def _start_drag(self, event) -> None:
        self._drag_offset = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _on_drag(self, event) -> None:
        offset = getattr(self, "_drag_offset", None)
        if offset is None:
            return
        # Coalesce: only the latest mouse position is applied, once per frame,
        # so a burst of motion events cannot pile up redraws (= lag).
        self._drag_target = (event.x_root - offset[0], event.y_root - offset[1])
        if not getattr(self, "_drag_pending", False):
            self._drag_pending = True
            self.root.after(8, self._apply_drag)

    def _apply_drag(self) -> None:
        self._drag_pending = False
        target = getattr(self, "_drag_target", None)
        if target is not None:
            self.root.geometry(f"+{target[0]}+{target[1]}")

    def _end_drag(self, _event) -> None:
        self._apply_drag()
        self._drag_offset = None
        self._drag_target = None

    def minimize(self) -> None:
        ctypes.windll.user32.ShowWindow(self._hwnd(), SW_MINIMIZE)

    def on_close(self) -> None:
        self.stop_event.set()
        self.root.destroy()


def main() -> None:
    try:  # crisp text on high-DPI screens
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    try:  # own taskbar identity, so Windows shows our icon instead of Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass
    root = tk.Tk()
    GenericBotApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
