"""Read a video as (timestamp, frame) pairs, in time chunks, with true presentation timestamps.

Screen recordings and many phone/drone exports have a variable frame rate: the published clips have
frame gaps from 16 to 64 ms and repeated frames. Frame index / nominal fps is therefore wrong by up
to tens of milliseconds, so every frame carries the decoder's own timestamp.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class VideoInfo:
    path: str
    width: int
    height: int
    n_frames: int
    nominal_fps: float
    duration_s: float


def _cv2():
    import cv2  # noqa: PLC0415 - optional dependency

    return cv2


def probe(path: str | Path) -> VideoInfo:
    cv2 = _cv2()
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise FileNotFoundError(f"cannot open video {path}")
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = float(cap.get(cv2.CAP_PROP_FPS)) or 0.0
    info = VideoInfo(
        str(path),
        int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        n,
        fps,
        n / fps if fps else 0.0,
    )
    cap.release()
    return info


def frames(
    path: str | Path, t0: float = 0.0, t1: float | None = None, stride: int = 1
) -> Iterator[tuple[int, float, np.ndarray]]:
    """Yield (frame_index, t_seconds, BGR frame) for frames with t0 <= t < t1.

    Seeking is by timestamp so a run can resume from any time chunk.
    """
    cv2 = _cv2()
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise FileNotFoundError(f"cannot open video {path}")
    if t0 > 0:
        cap.set(cv2.CAP_PROP_POS_MSEC, t0 * 1000.0)
    i = int(cap.get(cv2.CAP_PROP_POS_FRAMES))
    try:
        while True:
            ok, img = cap.read()
            if not ok:
                break
            t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            if t1 is not None and t >= t1:
                break
            if t >= t0 - 1e-6 and (i % stride == 0):
                yield i, t, img
            i += 1
    finally:
        cap.release()


def overlay_mask(shape: tuple[int, int], overlays) -> np.ndarray:
    """uint8 mask, 255 where the image shows the scene and 0 on screen-fixed overlays."""
    m = np.full(shape[:2], 255, np.uint8)
    for x0, y0, x1, y1 in overlays:
        m[max(y0, 0) : y1, max(x0, 0) : x1] = 0
    return m
