"""Saved settings of the generic Ctrl+click bot (shared by the script and the GUI)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional, Tuple

from lib.app_paths import PROJECT_ROOT, data_dir, settings_dir
from lib.position_clicker import GRID_COLUMNS, GRID_ROWS, slot_fraction

# %APPDATA%\FiveClickBot\ctrl-click-position.json
CONFIG_PATH = settings_dir() / "ctrl-click-position.json"
# Where older versions saved it: read once if nothing exists in AppData yet.
LEGACY_CONFIG_PATHS = (
    data_dir() / "config/ctrl-click-position.json",
    PROJECT_ROOT / "config/ctrl-click-position.json",
)
SIDE_LABELS = {"left": "gauche (ton inventaire)", "right": "droite (coffre)"}


@dataclass
class GenericConfig:
    side: str = "left"
    slot: Optional[int] = 1  # 1..25, None when a custom position was captured
    custom_fraction: Optional[Tuple[float, float]] = None
    interval_seconds: int = 155
    alt_tab: bool = True
    sale_confirmation: bool = False
    block_input: bool = True

    @property
    def fraction(self) -> Tuple[float, float]:
        if self.slot is None and self.custom_fraction is not None:
            return self.custom_fraction
        index = (self.slot or 1) - 1
        return slot_fraction(self.side, index // GRID_COLUMNS + 1, index % GRID_COLUMNS + 1)

    @property
    def label(self) -> str:
        if self.slot is None:
            return "position capturee"
        index = self.slot - 1
        row, col = index // GRID_COLUMNS + 1, index % GRID_COLUMNS + 1
        return f"case {self.slot} (ligne {row}, colonne {col}) {SIDE_LABELS[self.side]}"

    def describe(self) -> str:
        return (
            f"{self.label} | intervalle {self.interval_seconds}s | "
            f"Alt+Tab: {'oui' if self.alt_tab else 'non'} | "
            f"confirmation vente: {'oui' if self.sale_confirmation else 'non'}"
        )


def _slot_at(side: str, fraction: Tuple[float, float]) -> Optional[int]:
    """Return the grid slot whose centre is (almost) exactly ``fraction``."""
    for slot in range(1, GRID_ROWS * GRID_COLUMNS + 1):
        index = slot - 1
        fx, fy = slot_fraction(side, index // GRID_COLUMNS + 1, index % GRID_COLUMNS + 1)
        if abs(fx - fraction[0]) < 1e-6 and abs(fy - fraction[1]) < 1e-6:
            return slot
    return None


def load_config(path: Path = CONFIG_PATH) -> Optional[GenericConfig]:
    if path == CONFIG_PATH and not path.exists():
        # The next save writes to AppData, which completes the migration.
        path = next((legacy for legacy in LEGACY_CONFIG_PATHS if legacy.exists()), path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        # "fraction" = format of the first version of the script.
        side = data["side"] if data.get("side") in SIDE_LABELS else "left"
        slot = int(data["slot"]) if data.get("slot") is not None else None
        custom = data.get("custom_fraction")
        legacy = data.get("fraction") if "slot" not in data else None
        custom = custom or legacy
        if slot is None and custom:
            slot = _slot_at(side, (float(custom[0]), float(custom[1])))
            if slot is not None:
                custom = None
        return GenericConfig(
            side=side,
            slot=slot,
            custom_fraction=(float(custom[0]), float(custom[1])) if custom else None,
            interval_seconds=int(data.get("interval_seconds", 155)),
            alt_tab=bool(data.get("alt_tab", True)),
            sale_confirmation=bool(data.get("sale_confirmation", False)),
            block_input=bool(data.get("block_input", True)),
        )
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def save_config(config: GenericConfig, path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(config), indent=2, ensure_ascii=False), encoding="utf-8")
