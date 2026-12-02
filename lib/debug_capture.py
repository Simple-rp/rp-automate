"""Screenshots taken at the moments a run goes wrong.

A failed cycle tells you *that* the item was not found; it cannot tell you why.
The interesting cases all look identical in the log - the inventory never
opened, it opened on the wrong tab, the item really was absent, a prompt was
covering it - and by the time you read the log the screen is long gone. So the
failure points grab the screen instead, and leave the picture in ``debug/``.

Capture never raises: it runs inside a bot that is already failing, and losing
the run because the diagnostic could not write a file would be worse than
having no diagnostic.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from lib.app_paths import data_dir

Logger = Optional[Callable[[str], None]]

DEBUG_DIR = data_dir() / "debug"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "debug"


def save_debug_screenshot(
    reason: str,
    logger: Logger = None,
    directory: Path = DEBUG_DIR,
) -> Optional[Path]:
    """Write the whole desktop to ``directory``; return the path, or None.

    Every monitor, not just the FiveM window: half of what goes wrong here is
    something that is *not* the game - a launcher stealing focus, a Windows
    prompt, the game minimised entirely - and a window-only crop would frame
    all of those out of the picture.
    """
    try:
        # Imported here: only the image bots need OpenCV, not the GUI.
        import cv2
        import mss
        import numpy as np

        directory.mkdir(parents=True, exist_ok=True)
        # Milliseconds, because the two failure points fire within the same
        # second of each other and one must not overwrite the other.
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
        path = directory / f"{stamp}_{_slug(reason)}.png"

        with mss.mss() as capture:
            # monitors[0] is the union of every screen, not the first one.
            frame = np.array(capture.grab(capture.monitors[0]))

        image = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        # imencode rather than imwrite: imwrite goes through a non-Unicode path
        # on Windows and fails silently on any accented directory name.
        ok, buffer = cv2.imencode(".png", image)
        if not ok:
            raise RuntimeError("PNG encoding failed")
        path.write_bytes(buffer.tobytes())
    except Exception as exc:  # never let a diagnostic break the run
        if logger is not None:
            logger(f"Debug screenshot failed ({reason}): {exc!r}")
        return None

    if logger is not None:
        logger(f"Debug screenshot saved: {path}")
    return path
