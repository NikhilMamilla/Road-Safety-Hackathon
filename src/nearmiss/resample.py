"""Resample per-track samples onto a common time grid."""

from __future__ import annotations

import logging
import math

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

OUT_COLUMNS = ["track_id", "vtype", "w", "l", "t", "x", "y", "speed_ms", "heading_rad"]
_EPS = 1e-9  # grid points within this fraction of dt of a track end still count as inside


def resample_tracks(
    raw: pd.DataFrame, dt: float = 0.1, min_track_s: float = 1.0
) -> tuple[pd.DataFrame, dict]:
    """Put every track on the grid t = k*dt, inside [first sample, last sample] only (no extrapolation).

    x, y, speed are interpolated linearly; heading via its unwrapped angle, so +-pi is crossed the
    short way. A track's vtype, w, l are taken from its first sample. Tracks whose raw span is
    shorter than `min_track_s` (or that contain no grid point) are dropped.
    Returns (tidy table sorted by (track_id, t), stats dict).
    """
    df = raw.sort_values(["track_id", "t"], kind="stable")
    n_dup = int(df.duplicated(["track_id", "t"]).sum())
    if n_dup:
        df = df.drop_duplicates(["track_id", "t"], keep="first")
        log.warning("resample: dropped %d duplicate (track_id, t) rows", n_dup)

    ids = df["track_id"].to_numpy()
    t_all, x_all, y_all = (df[c].to_numpy(float) for c in ("t", "x", "y"))
    v_all, h_all = df["speed_ms"].to_numpy(float), df["heading_rad"].to_numpy(float)
    vt_all, w_all, l_all = df["vtype"].to_numpy(object), df["w"].to_numpy(float), df["l"].to_numpy(float)

    cut = np.flatnonzero(np.diff(ids)) + 1
    starts, ends = np.r_[0, cut], np.r_[cut, len(df)]
    counts_l: list[int] = []
    chunks: dict[str, list[np.ndarray]] = {c: [] for c in ("t", "x", "y", "v", "h")}
    kept: list[int] = []
    n_short = n_empty = 0

    for s, e in zip(starts, ends, strict=True):
        t = t_all[s:e]
        if e - s < 2 or t[-1] - t[0] < min_track_s:
            n_short += 1
            continue
        k0, k1 = math.ceil(t[0] / dt - _EPS), math.floor(t[-1] / dt + _EPS)
        if k1 < k0:
            n_empty += 1
            continue
        k = np.arange(k0, k1 + 1)
        tg = np.round(k * dt, 9)
        chunks["t"].append(tg)
        chunks["x"].append(np.interp(tg, t, x_all[s:e]))
        chunks["y"].append(np.interp(tg, t, y_all[s:e]))
        chunks["v"].append(np.interp(tg, t, v_all[s:e]))
        chunks["h"].append(np.arctan2(*_sincos(np.interp(tg, t, np.unwrap(h_all[s:e])))))
        kept.append(s)
        counts_l.append(len(tg))

    n_tracks_in = len(starts)
    stats = {
        "n_tracks_in": n_tracks_in,
        "n_tracks_out": len(kept),
        "dropped_short": n_short,
        "dropped_no_grid_point": n_empty,
        "duplicate_rows_removed": n_dup,
        "dt": dt,
        "min_track_s": min_track_s,
    }
    if n_short or n_empty:
        log.info("resample: dropped %d short and %d empty tracks of %d", n_short, n_empty, n_tracks_in)
    if not kept:
        return pd.DataFrame({c: [] for c in OUT_COLUMNS}), stats

    counts = np.array(counts_l)
    first = np.array(kept)
    out = pd.DataFrame(
        {
            "track_id": np.repeat(ids[first], counts).astype("int64"),
            "vtype": np.repeat(vt_all[first], counts),
            "w": np.repeat(w_all[first], counts),
            "l": np.repeat(l_all[first], counts),
            "t": np.concatenate(chunks["t"]),
            "x": np.concatenate(chunks["x"]),
            "y": np.concatenate(chunks["y"]),
            "speed_ms": np.concatenate(chunks["v"]),
            "heading_rad": np.concatenate(chunks["h"]),
        }
    )
    return out[OUT_COLUMNS], stats


def _sincos(angle: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(sin, cos) so that arctan2(*_sincos(a)) wraps a to [-pi, pi]."""
    return np.sin(angle), np.cos(angle)
