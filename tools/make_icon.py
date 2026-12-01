"""Generate the app icon (assets/icon/): an inventory grid + mouse cursor.

Run once: python tools/make_icon.py
Writes icon-<size>.png for several sizes and a multi-size icon.ico.
Drawn at 1024 px then downscaled, for smooth edges.
"""

from __future__ import annotations

import struct
from pathlib import Path

import cv2
import numpy as np

OUT_DIR = Path(__file__).resolve().parents[1] / "assets/icon"
# Every size Windows may ask for (16/20/24 small, 32/40/48 big at 100-150 % scaling).
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
S = 1024  # drawing canvas


def rounded_rect_mask(x0: int, y0: int, x1: int, y1: int, radius: int) -> np.ndarray:
    mask = np.zeros((S, S), np.uint8)
    cv2.rectangle(mask, (x0 + radius, y0), (x1 - radius, y1), 255, -1)
    cv2.rectangle(mask, (x0, y0 + radius), (x1, y1 - radius), 255, -1)
    for cx, cy in ((x0 + radius, y0 + radius), (x1 - radius, y0 + radius),
                   (x0 + radius, y1 - radius), (x1 - radius, y1 - radius)):
        cv2.circle(mask, (cx, cy), radius, 255, -1, cv2.LINE_AA)
    return mask


def blend(canvas: np.ndarray, mask: np.ndarray, color_bgr: tuple[int, int, int], opacity: float = 1.0) -> None:
    alpha = (mask.astype(np.float32) / 255.0 * opacity)[..., None]
    canvas[..., :3] = canvas[..., :3] * (1 - alpha) + np.array(color_bgr, np.float32) * alpha
    canvas[..., 3] = np.maximum(canvas[..., 3], mask.astype(np.float32) * opacity)


def draw() -> np.ndarray:
    canvas = np.zeros((S, S, 4), np.float32)

    # Background: rounded square, vertical blue gradient.
    bg_mask = rounded_rect_mask(32, 32, S - 32, S - 32, 210)
    t = np.linspace(0, 1, S, dtype=np.float32)[:, None, None]
    top, bottom = np.array([255, 150, 90], np.float32), np.array([200, 80, 40], np.float32)  # BGR
    gradient = top * (1 - t) + bottom * t
    alpha = (bg_mask.astype(np.float32) / 255.0)[..., None]
    canvas[..., :3] = gradient * alpha
    canvas[..., 3] = bg_mask

    # 3x3 inventory grid; the top-middle slot is the "selected" one.
    cell, gap, origin = 196, 44, 170
    for row in range(3):
        for col in range(3):
            x0 = origin + col * (cell + gap)
            y0 = origin + row * (cell + gap)
            mask = rounded_rect_mask(x0, y0, x0 + cell, y0 + cell, 40)
            if (row, col) == (0, 1):
                blend(canvas, mask, (255, 255, 255), 1.0)
            else:
                blend(canvas, mask, (255, 255, 255), 0.22)

    # Mouse cursor pointing at the selected slot: dark fill, white outline.
    tip = np.array([500, 330])
    arrow = np.array([[0, 0], [0, 430], [105, 330], [175, 480], [250, 445], [180, 300], [320, 300]], np.int32)
    points = (arrow * 0.95 + tip).astype(np.int32)
    outline = np.zeros((S, S), np.uint8)
    cv2.fillPoly(outline, [points], 255, cv2.LINE_AA)
    outline = cv2.dilate(outline, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (52, 52)))
    shadow = cv2.GaussianBlur(np.roll(outline, (18, 18), axis=(0, 1)), (0, 0), 14)
    blend(canvas, (shadow * (bg_mask / 255.0)).astype(np.uint8), (60, 25, 10), 0.55)
    blend(canvas, outline, (255, 255, 255), 1.0)
    fill = np.zeros((S, S), np.uint8)
    cv2.fillPoly(fill, [points], 255, cv2.LINE_AA)
    blend(canvas, fill, (39, 27, 20), 1.0)

    return np.clip(canvas, 0, 255).astype(np.uint8)


def downscale(image: np.ndarray, size: int) -> np.ndarray:
    """Resize in steps (halving) then sharpen small sizes so they stay crisp."""
    current = image
    while current.shape[0] // 2 >= size * 2:
        current = cv2.resize(current, (current.shape[1] // 2, current.shape[0] // 2), interpolation=cv2.INTER_AREA)
    small = cv2.resize(current, (size, size), interpolation=cv2.INTER_AREA)
    if size <= 64:
        amount = 0.9 if size <= 32 else 0.5
        rgb = small[..., :3].astype(np.float32)
        blurred = cv2.GaussianBlur(rgb, (0, 0), 0.8)
        small[..., :3] = np.clip(rgb + amount * (rgb - blurred), 0, 255).astype(np.uint8)
    return small


def write_ico(path: Path, pngs: list[tuple[int, bytes]]) -> None:
    """ICO container with PNG-compressed entries (supported since Vista)."""
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, blobs = b"", b""
    for size, data in pngs:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    path.write_bytes(header + entries + blobs)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    image = draw()
    pngs: list[tuple[int, bytes]] = []
    for size in SIZES:
        small = downscale(image, size)
        ok, buffer = cv2.imencode(".png", small)
        assert ok
        (OUT_DIR / f"icon-{size}.png").write_bytes(buffer.tobytes())
        pngs.append((size, buffer.tobytes()))
    write_ico(OUT_DIR / "icon.ico", pngs)
    print(f"Icons written to {OUT_DIR}")


if __name__ == "__main__":
    main()
