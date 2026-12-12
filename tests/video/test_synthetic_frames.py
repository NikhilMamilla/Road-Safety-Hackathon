"""End-to-end on rendered frames with moving boxes: known trajectories in, the same trajectories out."""

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from nearmiss.schema import validate_tracks  # noqa: E402
from nearmiss_video import motion  # noqa: E402
from nearmiss_video.align import Similarity  # noqa: E402
from nearmiss_video.stabilize import Stabilizer, apply_affine, drift_px  # noqa: E402
from nearmiss_video.totable import load_video_tracks, raw_table, to_dataset_csv  # noqa: E402
from nearmiss_video.tracker import Tracker  # noqa: E402

W, H = 640, 360
SIM = Similarity(scale=0.1, theta=0.0, tx=0.0, ty=36.0, reflect=True)  # 10 px/m, y up


def _background(seed=0):
    rng = np.random.default_rng(seed)
    bg = np.full((H, W, 3), 90, np.uint8)
    for _ in range(400):  # static texture so feature matching has something to hold on to
        x, y = rng.integers(0, W - 8), rng.integers(0, H - 8)
        bg[y : y + 6, x : x + 6] = rng.integers(0, 255, 3)
    bg[150:250] = 70  # the road
    return bg


VEHICLES = [  # (x0 m, y m, speed m/s, length px, width px, colour)
    (2.0, 20.0, 10.0, 45, 20, (240, 240, 240)),
    (60.0, 15.0, -7.0, 22, 9, (40, 40, 220)),
    (10.0, 13.0, 5.0, 45, 20, (40, 220, 220)),
]


def _render(t, shift):
    img = _background()
    truth = []
    for x0, y, v, length, width, col in VEHICLES:
        xm = x0 + v * t
        px = SIM.to_px(np.array([[xm, y]]))[0]
        cx, cy = int(round(px[0])), int(round(px[1]))
        cv2.rectangle(img, (cx - length // 2, cy - width // 2), (cx + length // 2, cy + width // 2), col, -1)
        truth.append((xm, y))
    M = np.float32([[1, 0, shift[0]], [0, 1, shift[1]]])  # drone drift
    return cv2.warpAffine(img, M, (W, H), borderMode=cv2.BORDER_REPLICATE), np.array(truth)


def test_moving_boxes_round_trip(tmp_path):
    times = np.arange(0, 4.0, 1 / 30)
    shifts = [(3 * np.sin(t), 2 * np.cos(t) - 2) for t in times]
    frames = [_render(t, s) for t, s in zip(times, shifts, strict=True)]
    stab = Stabilizer(frames[0][0], scale=1.0, n_features=3000)
    As = [stab.register(f) for f, _ in frames]
    assert all(a.ok for a in As)
    # recovered drift equals the injected drift (relative to frame 0) to about a pixel (0.1 m here)
    pts = np.array([[W / 2, H / 2], [0, 0], [W, 0], [0, H], [W, H]], float)
    errs_px = []
    for a, s in zip(As, shifts, strict=True):
        exp = pts + np.array([shifts[0][0] - s[0], shifts[0][1] - s[1]])
        errs_px.append(np.hypot(*(apply_affine(a.A, pts) - exp).T))
    errs_px = np.array(errs_px)
    assert errs_px[:, 0].max() < 1.0  # image centre
    assert errs_px.max() < 1.5  # corners
    assert max(drift_px(a.A, W, H) for a in As) > 3  # the test really had drift
    warped = [
        cv2.warpAffine(f, a.A, (W, H), borderMode=cv2.BORDER_REPLICATE) for (f, _), a in zip(frames, As, strict=True)
    ]
    bg = motion.median_background(warped)
    valid = np.full((H, W), 255, np.uint8)
    tr = Tracker()
    errs = []
    for t, w, (_, truth) in zip(times, warped, frames, strict=True):
        b = motion.blobs(w, bg, valid, min_area=60)
        xy = SIM.to_m(b[:, :2]) if len(b) else np.zeros((0, 2))
        # frame 0 drift is part of the reference: undo it to compare with the truth
        if len(xy):
            d = np.linalg.norm(xy[:, None] - truth[None], axis=2)
            errs.extend(d.min(axis=1))
        tr.step(t, xy, ["car"] * len(xy), np.full(len(xy), 0.9))
    tracks = tr.result()
    assert len(tracks) == 3
    assert np.median(errs) < 0.4  # metres (frame-0 drift is < 0.4 m)
    tidy = load_video_tracks(to_dataset_csv(raw_table(tracks), tmp_path / "t.csv"), "synthetic")
    validate_tracks(tidy)
    speeds = sorted(tidy.groupby("track_id")["speed_ms"].median().round(0))
    assert speeds == [5.0, 7.0, 10.0]


def test_apply_affine_identity():
    A = np.array([[1.0, 0, 0], [0, 1.0, 0]])
    p = np.array([[1.0, 2.0], [3.0, 4.0]])
    assert np.allclose(apply_affine(A, p), p)
