"""Moving-blob detector: the bootstrap used only to find the time/space alignment to the CSVs.

On stabilised frames, the per-pixel temporal median of the clip is the empty road (wherever traffic
moves); a vehicle is a blob that differs from it. Stationary vehicles become background and are
missed, which is acceptable for alignment (moving traffic is the distinctive signal) but not for the
real detector.
"""

from __future__ import annotations

import numpy as np


def _cv2():
    import cv2  # noqa: PLC0415

    return cv2


def median_background(stab_frames: list[np.ndarray]) -> np.ndarray:
    """Per-pixel median of up to ~60 evenly spaced stabilised frames (uint8 BGR)."""
    idx = np.linspace(0, len(stab_frames) - 1, min(len(stab_frames), 60)).round().astype(int)
    return np.median(np.stack([stab_frames[i] for i in idx]), axis=0).astype(np.uint8)


def body_mask(frame: np.ndarray, background: np.ndarray, bright: int = 30, chroma: float = 0.06) -> np.ndarray:
    """Foreground that is not a cast shadow: brighter than the road, or a different colour.

    A shadow darkens the road without changing its chromaticity, so it fails both tests. Dark
    grey/black vehicles also fail them: this mask is for calibration (unbiased body centres of most
    vehicles), not for detection.
    """
    f = frame.astype(np.float32)
    b = background.astype(np.float32)
    brighter = (f.max(axis=2) - b.max(axis=2)) > bright
    cf = f / (f.sum(axis=2, keepdims=True) + 1.0)
    cb = b / (b.sum(axis=2, keepdims=True) + 1.0)
    coloured = (np.abs(cf - cb).sum(axis=2) > chroma) & (np.abs(f - b).max(axis=2) > bright)
    return brighter | coloured


def blobs(
    frame: np.ndarray,
    background: np.ndarray,
    valid: np.ndarray,
    thresh: int = 28,
    min_area: int = 40,
    max_area: int = 20000,
    shadow_free: bool = False,
) -> np.ndarray:
    """Foreground blobs as rows (x, y, area) in pixels. shadow_free: body pixels only (body_mask)."""
    cv2 = _cv2()
    if shadow_free:
        fg = (body_mask(frame, background) & (valid > 0)).astype(np.uint8) * 255
        min_area = max(min_area // 2, 10)
    else:
        d = cv2.absdiff(frame, background).max(axis=2)
        fg = ((d > thresh) & (valid > 0)).astype(np.uint8) * 255
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, _, stats, cent = cv2.connectedComponentsWithStats(fg, connectivity=8)
    area = stats[1:, cv2.CC_STAT_AREA]
    keep = (area >= min_area) & (area <= max_area)
    return np.column_stack([cent[1:][keep], area[keep]]) if n > 1 else np.zeros((0, 3))
