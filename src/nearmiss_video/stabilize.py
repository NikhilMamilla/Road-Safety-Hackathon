"""Register every frame to a reference frame so that pixel positions share one ground frame.

A hovering drone drifts and yaws slightly. Each frame is matched to the reference frame with ORB
features and a RANSAC similarity (rotation, uniform scale, translation). Vehicles are moving
outliers and are rejected by RANSAC; screen-fixed overlays are masked out because they would pull
the estimate towards "no motion".
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Registration:
    A: np.ndarray  # 2x3, maps this frame's pixels to reference pixels
    n_inliers: int
    ok: bool


def _cv2():
    import cv2  # noqa: PLC0415

    return cv2


class Stabilizer:
    """ORB + RANSAC similarity to a fixed reference frame (no accumulated drift)."""

    def __init__(self, ref_bgr: np.ndarray, mask: np.ndarray | None = None, scale: float = 0.5, n_features: int = 4000):
        cv2 = _cv2()
        self.scale = scale
        self.orb = cv2.ORB_create(nfeatures=n_features, fastThreshold=10)
        self.matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
        self.mask = None if mask is None else self._small(mask, cv2.INTER_NEAREST)
        g = self._gray(ref_bgr)
        self.ref_kp, self.ref_des = self.orb.detectAndCompute(g, self.mask)
        self.last = np.array([[1.0, 0, 0], [0, 1.0, 0]])

    def _small(self, img, interp=None):
        cv2 = _cv2()
        if self.scale == 1.0:
            return img
        return cv2.resize(img, None, fx=self.scale, fy=self.scale, interpolation=interp or cv2.INTER_AREA)

    def _gray(self, bgr):
        cv2 = _cv2()
        return self._small(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY))

    def register(self, bgr: np.ndarray) -> Registration:
        cv2 = _cv2()
        kp, des = self.orb.detectAndCompute(self._gray(bgr), self.mask)
        if des is None or self.ref_des is None or len(kp) < 10:
            return Registration(self.last.copy(), 0, False)
        pairs = self.matcher.knnMatch(des, self.ref_des, k=2)
        good = [m for m, *rest in pairs if rest and m.distance < 0.75 * rest[0].distance]
        if len(good) < 10:
            return Registration(self.last.copy(), len(good), False)
        src = np.float32([kp[m.queryIdx].pt for m in good]) / self.scale
        dst = np.float32([self.ref_kp[m.trainIdx].pt for m in good]) / self.scale
        A, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=2.0, maxIters=4000)
        n = int(inl.sum()) if inl is not None else 0
        if A is None or n < 15:
            return Registration(self.last.copy(), n, False)
        self.last = A
        return Registration(A, n, True)


def apply_affine(A: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """Apply a 2x3 affine to an (n, 2) array of points."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    return xy @ A[:, :2].T + A[:, 2]


def drift_px(A: np.ndarray, width: int, height: int) -> float:
    """Largest displacement (px) of the four image corners under A: how far the view moved."""
    c = np.array([[0, 0], [width, 0], [0, height], [width, height]], float)
    return float(np.max(np.hypot(*(apply_affine(A, c) - c).T)))
