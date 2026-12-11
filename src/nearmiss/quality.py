"""Per-site data-quality report. Heuristics, not ground truth: see docs/DATA.md."""

from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd

from nearmiss.config import QualityCfg

log = logging.getLogger(__name__)


def quality_report(
    raw: pd.DataFrame, tracks: pd.DataFrame, cfg: QualityCfg | None = None, min_track_s: float = 1.0
) -> dict:
    """Quality of one site. `raw` is load_site() output (sorted by track_id, t); `tracks` the resampled table.

    Returns a JSON-serialisable dict: n_tracks_raw, n_rows_raw, dropped_short, teleports,
    id_switches, duplicates, sampling. Also logged at INFO.
    """
    cfg = cfg or QualityCfg()
    g = raw.groupby("track_id", sort=True)
    first, last = g.head(1).reset_index(drop=True), g.tail(1).reset_index(drop=True)
    n_tracks = len(first)
    n_short = int(((last["t"] - first["t"] < min_track_s) | (g.size().to_numpy() < 2)).sum())
    rep = {
        "n_tracks_raw": n_tracks,
        "n_rows_raw": int(len(raw)),
        "dropped_short": {"min_track_s": min_track_s, "n": n_short, "share": _share(n_short, n_tracks)},
        "teleports": _teleports(raw, cfg),
        "id_switches": _id_switches(raw, first, last, cfg),
        "duplicates": _duplicates(raw, tracks, cfg),
        "sampling": _sampling(raw, cfg),
    }
    log.info("quality report: %s", json.dumps(rep))
    return rep


def _share(n: int, total: int) -> float:
    return round(n / total, 5) if total else 0.0


def _teleports(raw: pd.DataFrame, cfg: QualityCfg) -> dict:
    ids, t = raw["track_id"].to_numpy(), raw["t"].to_numpy()
    dt = np.diff(t)
    same = (ids[1:] == ids[:-1]) & (dt > 0)
    v = np.hypot(np.diff(raw["x"].to_numpy()), np.diff(raw["y"].to_numpy()))[same] / dt[same]
    hit = v > cfg.max_speed_ms
    tids = ids[1:][same][hit]
    return {
        "threshold_ms": cfg.max_speed_ms,
        "n_events": int(hit.sum()),
        "n_tracks": int(np.unique(tids).size),
        "max_implied_speed_ms": round(float(v.max()), 2) if v.size else 0.0,
    }


def _id_switches(raw, first, last, cfg: QualityCfg) -> dict:
    """Tracks that start/end away from the observed area's edge and recording start/end, paired
    by an abrupt end followed closely (time, space) by an abrupt start of another track."""
    x, y = raw["x"].to_numpy(), raw["y"].to_numpy()
    lo_x, hi_x = np.percentile(x, [0.1, 99.9])
    lo_y, hi_y = np.percentile(y, [0.1, 99.9])
    t0, t1 = float(raw["t"].min()), float(raw["t"].max())
    # margin is capped per axis so a narrow carriageway (DEL5 is ~8 m wide) is not all "edge"
    mx = min(cfg.edge_margin_m, 0.1 * (hi_x - lo_x))
    my = min(cfg.edge_margin_m, 0.1 * (hi_y - lo_y))

    def abrupt(rows: pd.DataFrame, at_start: bool) -> np.ndarray:
        rx, ry, rt = rows["x"].to_numpy(), rows["y"].to_numpy(), rows["t"].to_numpy()
        edge = np.minimum.reduce([rx - lo_x - mx, hi_x - rx - mx, ry - lo_y - my, hi_y - ry - my]) <= 0
        edge_time = rt <= t0 + cfg.time_margin_s if at_start else rt >= t1 - cfg.time_margin_s
        return ~(edge | edge_time)

    a_start, a_end = abrupt(first, True), abrupt(last, False)
    s = first[a_start].sort_values("t")
    st, sx, sy, sid = (s[c].to_numpy() for c in ("t", "x", "y", "track_id"))
    pairs = 0
    involved: set[int] = set()
    for _, e in last[a_end].iterrows():
        lo = np.searchsorted(st, e["t"] - 0.3, "left")  # tolerate a little overlap
        hi = np.searchsorted(st, e["t"] + cfg.id_switch_max_gap_s, "right")
        near = np.hypot(sx[lo:hi] - e["x"], sy[lo:hi] - e["y"]) <= cfg.id_switch_max_dist_m
        near &= sid[lo:hi] != e["track_id"]
        if near.any():
            pairs += int(near.sum())
            involved.add(int(e["track_id"]))
            involved.update(int(i) for i in sid[lo:hi][near])
    return {
        "n_abrupt_starts": int(a_start.sum()),
        "n_abrupt_ends": int(a_end.sum()),
        "n_suspected_pairs": pairs,
        "n_tracks_involved": len(involved),
        "track_ids": sorted(involved),
    }


def _duplicates(raw: pd.DataFrame, tracks: pd.DataFrame, cfg: QualityCfg) -> dict:
    n_rows = int(raw.duplicated(["track_id", "t"]).sum())
    t = tracks["t"].to_numpy()
    order = np.argsort(t, kind="stable")
    ts, ids = t[order], tracks["track_id"].to_numpy()[order]
    xs, ys = tracks["x"].to_numpy()[order], tracks["y"].to_numpy()[order]
    cut = np.flatnonzero(np.diff(ts)) + 1
    keys: list[np.ndarray] = []
    for s, e in zip(np.r_[0, cut], np.r_[cut, len(ts)], strict=True):
        if e - s < 2:
            continue
        d = np.hypot(xs[s:e, None] - xs[None, s:e], ys[s:e, None] - ys[None, s:e])
        i, j = np.nonzero(np.triu(d < cfg.duplicate_dist_m, k=1))
        if i.size:
            a, b = ids[s:e][i], ids[s:e][j]
            keys.append(np.minimum(a, b).astype(np.int64) * (1 << 32) + np.maximum(a, b))
    n_pairs = 0
    if keys:
        _, counts = np.unique(np.concatenate(keys), return_counts=True)
        n_pairs = int((counts >= cfg.duplicate_min_frames).sum())
    return {"n_duplicate_rows": n_rows, "n_overlapping_track_pairs": n_pairs}


def _sampling(raw: pd.DataFrame, cfg: QualityCfg) -> dict:
    ids, t = raw["track_id"].to_numpy(), raw["t"].to_numpy()
    dt = np.diff(t)[ids[1:] == ids[:-1]]
    pos = dt[dt > 0]
    nominal = float(np.median(pos)) if pos.size else 0.0
    irregular = int(((pos < 0.5 * nominal) | (pos > 1.5 * nominal)).sum()) if pos.size else 0
    gaps = dt > cfg.max_gap_s
    gap_ids = ids[1:][ids[1:] == ids[:-1]][gaps]
    return {
        "nominal_dt_s": round(nominal, 6),
        "n_nonpositive_dt": int((dt <= 0).sum()),
        "n_irregular_dt": irregular,
        "share_irregular_dt": _share(irregular, int(pos.size)),
        "n_gaps": int(gaps.sum()),
        "n_tracks_with_gaps": int(np.unique(gap_ids).size),
        "max_dt_s": round(float(dt.max()), 4) if dt.size else 0.0,
    }
