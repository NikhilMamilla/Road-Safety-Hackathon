"""Synthetic traffic with known answers, shared by the video-pipeline tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from nearmiss_video.align import Similarity


def traffic(duration_s: float = 300.0, seed: int = 0, n_lanes: int = 3, road_m: float = 180.0) -> pd.DataFrame:
    """Tidy 0.1 s table: vehicles crossing a straight road along +x at constant, varied speeds."""
    rng = np.random.default_rng(seed)
    rows, tid = [], 0
    for lane in range(n_lanes):
        t = rng.uniform(0, 3)
        while t < duration_s:
            speed = rng.uniform(5, 15)
            vtype = rng.choice(["car", "two_wheeler", "three_wheeler"], p=[0.5, 0.35, 0.15])
            ts = np.round(np.arange(np.ceil(t * 10) / 10, min(t + road_m / speed, duration_s), 0.1), 1)
            if len(ts) > 10:
                x = (ts - t) * speed
                y = 1.75 + 3.5 * lane + rng.normal(0, 0.1)
                for tt, xx in zip(ts, x, strict=True):
                    rows.append((tid, vtype, 2.0, 5.0, tt, xx, y, speed, 0.0))
                tid += 1
            t += rng.exponential(4.0) + 1.0
    df = pd.DataFrame(rows, columns=["track_id", "vtype", "w", "l", "t", "x", "y", "speed_ms", "heading_rad"])
    return df.sort_values(["track_id", "t"]).reset_index(drop=True)


TRUE_SIM = Similarity(scale=0.1, theta=0.01, tx=-12.0, ty=55.0, reflect=True)


def video_points(
    gt: pd.DataFrame,
    t_offset: float,
    duration_s: float = 15.0,
    sim: Similarity = TRUE_SIM,
    noise_px: float = 1.0,
    seed=1,
) -> np.ndarray:
    """Blob rows (frame, t_video, x_px, y_px, area) seen through `sim` at irregular frame times."""
    rng = np.random.default_rng(seed)
    gaps = rng.choice([1 / 60, 1 / 30, 1 / 20], size=int(duration_s * 40), p=[0.1, 0.8, 0.1])
    times = np.cumsum(gaps)
    times = times[times < duration_s]
    from nearmiss_video.align import GtIndex

    gti = GtIndex(gt)
    rows = []
    for f, tv in enumerate(times):
        _, xy, _, _ = gti.at(tv + t_offset)
        if len(xy) == 0:
            continue
        px = sim.to_px(xy) + rng.normal(0, noise_px, (len(xy), 2))
        for x, y in px:
            rows.append((f, tv, x, y, 300.0))
    return np.array(rows, float)
