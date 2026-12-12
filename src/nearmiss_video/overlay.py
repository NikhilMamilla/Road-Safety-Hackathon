"""Draw ground-truth positions (from a CSV, via an alignment) and detections on a video frame."""

from __future__ import annotations

import numpy as np

from nearmiss_video.align import Alignment, GtIndex
from nearmiss_video.stabilize import apply_affine

COLORS = {
    "two_wheeler": (0, 0, 255),
    "bicycle": (0, 128, 255),
    "car": (0, 255, 0),
    "three_wheeler": (0, 255, 255),
    "bus": (255, 0, 255),
    "heavy": (255, 0, 0),
    "medium": (255, 255, 0),
    "pedestrian": (255, 255, 255),
}


def draw_gt(
    img: np.ndarray, gti: GtIndex, al: Alignment, t_video: float, A_frame: np.ndarray | None = None, r: int = 7
):
    """Circles at CSV positions projected into this frame's pixels (A_frame: frame -> reference)."""
    import cv2  # noqa: PLC0415

    _, xy, vt, _ = gti.at(float(al.csv_time(t_video)))
    if len(xy) == 0:
        return img
    px = al.sim.to_px(xy)
    if A_frame is not None:  # reference -> this frame
        Ainv = cv2.invertAffineTransform(A_frame)
        px = apply_affine(Ainv, px)
    for (x, y), v in zip(px, vt, strict=True):
        cv2.circle(img, (int(round(x)), int(round(y))), r, COLORS.get(v, (200, 200, 200)), 2)
    return img
