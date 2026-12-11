"""Smoothed kinematics: velocity, acceleration, and a trustworthy heading for each row.

Positions are never differentiated raw. Each track is smoothed on its own (never across a track
boundary) and velocity/acceleration come from the smoothing filter's own derivative.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.signal import savgol_filter

from nearmiss.config import KinematicsCfg

ADDED = [
    "k",
    "xs",
    "ys",
    "vx",
    "vy",
    "ax",
    "ay",
    "speed_s",
    "heading_used",
    "stationary",
    "heading_reliable",
    "heading_held",
]


def _odd_window(window_s: float, dt: float, polyorder: int, n: int) -> int:
    """Odd number of samples for the window, shrunk to fit a short track; 0 if impossible."""
    w = int(round(window_s / dt)) | 1  # force odd
    w = min(w, n if n % 2 else n - 1)
    return w if w > polyorder else 0


def _smooth_track(x: np.ndarray, y: np.ndarray, dt: float, cfg: KinematicsCfg) -> tuple[np.ndarray, ...]:
    """(xs, ys, vx, vy, ax, ay) for one track."""
    n = len(x)
    w = _odd_window(cfg.window_s, dt, cfg.polyorder, n)
    if cfg.method == "savgol" and w:
        out = []
        for p in (x, y):
            out.append(savgol_filter(p, w, cfg.polyorder, deriv=0, delta=dt, mode="interp"))
        for d in (1, 2):
            for p in (x, y):
                out.append(savgol_filter(p, w, cfg.polyorder, deriv=d, delta=dt, mode="interp"))
        xs, ys, vx, vy, ax, ay = out
        return xs, ys, vx, vy, ax, ay
    # moving average (also the fallback for tracks too short for the polynomial order). The window is
    # centred and shrinks symmetrically at the track ends, which keeps linear motion exact there.
    h = max(int(round(cfg.window_s / dt)) // 2, 1) if cfg.method == "moving_average" else 1
    hw = np.minimum(np.minimum(h, np.arange(n)), np.arange(n)[::-1])
    i = np.arange(n)

    def sym_mean(p: np.ndarray) -> np.ndarray:
        c = np.r_[0.0, np.cumsum(p)]
        return (c[i + hw + 1] - c[i - hw]) / (2 * hw + 1)

    xs, ys = sym_mean(x), sym_mean(y)
    if n < 2:
        z = np.zeros(n)
        return xs, ys, z, z, z, z
    vx, vy = np.gradient(xs, dt), np.gradient(ys, dt)
    ax, ay = np.gradient(vx, dt), np.gradient(vy, dt)
    return xs, ys, vx, vy, ax, ay


def add_kinematics(tracks: pd.DataFrame, cfg: KinematicsCfg | None = None, dt: float = 0.1) -> pd.DataFrame:
    """Return `tracks` (reset index) plus ADDED columns.

    k              integer time index, round(t / dt)
    xs, ys         smoothed position (m)
    vx, vy, ax, ay smoothed velocity (m/s) and acceleration (m/s^2)
    speed_s        hypot(vx, vy)
    stationary     speed_s < min_moving_speed_ms
    heading_used   atan2(vy, vx) where moving; else the last moving heading of the same track
    heading_reliable  False only where a vehicle is slow and has no earlier moving heading
    heading_held   True where heading_used was carried over from earlier motion
    Requires rows sorted by (track_id, t), as validate_tracks guarantees.
    """
    cfg = cfg or KinematicsCfg()
    df = tracks.reset_index(drop=True).copy()
    ids = df["track_id"].to_numpy()
    n = len(df)
    cut = np.flatnonzero(np.diff(ids)) + 1
    starts, ends = np.r_[0, cut], np.r_[cut, n]

    x, y = df["x"].to_numpy(float), df["y"].to_numpy(float)
    cols = {c: np.empty(n) for c in ("xs", "ys", "vx", "vy", "ax", "ay")}
    for s, e in zip(starts, ends, strict=True):
        for name, arr in zip(cols, _smooth_track(x[s:e], y[s:e], dt, cfg), strict=True):
            cols[name][s:e] = arr
    for name, arr in cols.items():
        df[name] = arr
    df["k"] = np.round(df["t"].to_numpy() / dt).astype(np.int64)
    df["speed_s"] = np.hypot(df["vx"], df["vy"])
    stationary = (df["speed_s"] < cfg.min_moving_speed_ms).to_numpy()
    df["stationary"] = stationary

    # heading: velocity direction while moving, held through slow stretches
    i = np.arange(n)
    lo = np.repeat(starts, ends - starts)
    last_moving = np.maximum.accumulate(np.where(~stationary, i, -1))
    has_prev = last_moving >= lo
    h_motion = np.arctan2(df["vy"].to_numpy(), df["vx"].to_numpy())
    heading = np.where(has_prev, h_motion[np.clip(last_moving, 0, n - 1)], df["heading_rad"].to_numpy())
    df["heading_used"] = heading
    df["heading_reliable"] = has_prev
    df["heading_held"] = has_prev & stationary
    return df


def speed_agreement(kin: pd.DataFrame, moving_only: bool = True) -> dict:
    """How far the smoothed speed is from the dataset's Speed column (m/s). Rows are compared 1:1."""
    d = np.abs(kin["speed_s"] - kin["speed_ms"])
    if moving_only:
        d = d[~kin["stationary"]]
    return {
        "n_rows": int(d.size),
        "median_abs_diff_ms": float(d.median()),
        "p90_abs_diff_ms": float(d.quantile(0.9)),
        "p99_abs_diff_ms": float(d.quantile(0.99)),
        "median_relative": float((d / kin.loc[d.index, "speed_ms"].clip(lower=0.5)).median()),
    }
