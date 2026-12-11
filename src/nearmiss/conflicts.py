"""Conflict detection: pair-timestep measures -> one event per pair encounter.

    tracks --kinematics--> kin --pairs--> (ia, ib) --pair_metrics--> pair-timestep table
           --pair_pet--> PET per pair --build_events--> events

Run as a module: python -m nearmiss.conflicts --site DEL5 --data data/raw/DEL5 --out results/DEL5/events.parquet
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import math
import sys
import time
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd

from nearmiss import metrics as M
from nearmiss.config import Config, load_config
from nearmiss.kinematics import add_kinematics
from nearmiss.pairs import generate_pairs
from nearmiss.schema import validate_tracks

log = logging.getLogger(__name__)

EVENT_COLUMNS = [
    "conflict_id",
    "site",
    "t_start",
    "t_end",
    "a_id",
    "b_id",
    "a_type",
    "b_type",
    "involves_two_wheeler",
    "involves_pedestrian_or_bicycle",
    "ttc_min_s",
    "t_at_ttc_min",
    "pet_s",
    "drac_max_ms2",
    "lateral_clearance_min_m",
    "rel_speed_at_ttc_min_ms",
    "approach_angle_deg",
    "x",
    "y",
    "conflict_type",
    "severity",
    "severity_data_driven",
    "gap_min_m",
    "quality_flags",
]
_KEY = 1 << 32  # composite (pair, k) key multiplier


def _state(kin_arrays: dict[str, np.ndarray], rows: np.ndarray, scale: float) -> M.State:
    g = kin_arrays
    return M.State(
        g["xs"][rows], g["ys"][rows], g["vx"][rows], g["vy"][rows], g["h"][rows], g["w"][rows], g["l"][rows]
    ).scaled(scale)


def _arrays(kin: pd.DataFrame) -> dict[str, np.ndarray]:
    return {
        "xs": kin["xs"].to_numpy(float),
        "ys": kin["ys"].to_numpy(float),
        "vx": kin["vx"].to_numpy(float),
        "vy": kin["vy"].to_numpy(float),
        "h": kin["heading_used"].to_numpy(float),
        "w": kin["w"].to_numpy(float),
        "l": kin["l"].to_numpy(float),
        "stationary": kin["stationary"].to_numpy(),
        "held": kin["heading_held"].to_numpy(),
        "two": (kin["vtype"] == "two_wheeler").to_numpy(),
        "k": kin["k"].to_numpy(),
        "id": kin["track_id"].to_numpy(),
    }


def pair_metrics(kin: pd.DataFrame, ia: np.ndarray, ib: np.ndarray, cfg: Config) -> pd.DataFrame:
    """Measures for every pair-timestep, computed in batches. One row per (ia, ib).

    Columns: ia, ib (kin row indices), k (time index), pair (dense id of the (a, b) track pair),
    gap, ttc, drac (floored DRAC, m/s^2), closing, lat (lateral clearance, inf if n/a), rel_speed,
    ang (approach angle, deg), close_pass, held (a heading was held from earlier motion).
    inf means "none within the horizon / not applicable".
    """
    mc, pc = cfg.metrics, cfg.pairs
    g = _arrays(kin)
    cols: dict[str, list[np.ndarray]] = {
        c: [] for c in ("gap", "ttc", "drac", "closing", "lat", "rel_speed", "ang", "close_pass")
    }
    for s in range(0, len(ia), pc.batch_size):
        a_rows, b_rows = ia[s : s + pc.batch_size], ib[s : s + pc.batch_size]
        a, b = _state(g, a_rows, mc.footprint_scale), _state(g, b_rows, mc.footprint_scale)
        gap, closing = M.closing_speed_and_gap(a, b)
        _, drac = M.drac(closing, gap, mc.min_gap_m)
        lat, _ = M.lateral_clearance(a, b, mc.lateral.same_direction_max_deg, mc.lateral.lat_long_window_m)
        two_pair = g["two"][a_rows] | g["two"][b_rows]
        lat = np.where(two_pair, lat, np.inf)
        slow = closing < mc.min_closing_speed_ms  # below the noise floor TTC/DRAC are not reported
        cols["gap"].append(gap)
        cols["ttc"].append(np.where(slow, np.inf, M.ttc_2d(a, b, mc.ttc_horizon_s)))
        cols["drac"].append(np.where(slow, 0.0, drac))
        cols["closing"].append(closing)
        cols["lat"].append(lat)
        cols["rel_speed"].append(M.relative_speed(a, b))
        cols["ang"].append(M.approach_angle_deg(a, b))
        cols["close_pass"].append((lat < mc.lateral.close_pass_lateral_m) & ~g["stationary"][a_rows])
    n = len(ia)
    cat = lambda name, dtype: np.concatenate(cols[name]).astype(dtype) if n else np.array([], dtype=dtype)  # noqa: E731
    pt = pd.DataFrame(
        {
            "ia": ia.astype(np.int32),
            "ib": ib.astype(np.int32),
            "k": g["k"][ia].astype(np.int32),
            "gap": cat("gap", np.float32),
            "ttc": cat("ttc", np.float32),
            "drac": cat("drac", np.float32),
            "closing": cat("closing", np.float32),
            "lat": cat("lat", np.float32),
            "rel_speed": cat("rel_speed", np.float32),
            "ang": cat("ang", np.float32),
            "close_pass": cat("close_pass", bool),
            "held": g["held"][ia] | g["held"][ib],
        }
    )
    key = g["id"][ia].astype(np.int64) * _KEY + g["id"][ib].astype(np.int64)
    pt["pair"] = np.unique(key, return_inverse=True)[1].astype(np.int32) if n else np.array([], dtype=np.int32)
    return pt.sort_values(["pair", "k"], kind="stable").reset_index(drop=True)


def pair_pet(kin: pd.DataFrame, pt: pd.DataFrame, cfg: Config, dt: float = 0.1) -> pd.DataFrame:
    """PET per pair (see metrics.pet_from_rasters), restricted as the config says.

    Only pairs seen within `pair_radius_m` at some timestep are considered, and the PET window must lie
    within that candidate window +- `window_pad_s`. Pairs in plain following (90th-percentile approach angle
    below `following_angle_deg`) are skipped unless `include_following`. Returns one row per pair id:
    pair, pet_s, pet_lo, pet_hi (inf / NaN when none).
    """
    pc = cfg.metrics.pet
    g = _arrays(kin)
    ids = g["id"]
    cut = np.flatnonzero(np.diff(ids)) + 1
    span = {int(ids[s]): (s, e) for s, e in zip(np.r_[0, cut], np.r_[cut, len(ids)], strict=True)}
    t_all = kin["t"].to_numpy(float)
    scale = cfg.metrics.footprint_scale
    cache: dict[int, M.Raster] = {}

    def raster(tid: int) -> M.Raster:
        if tid not in cache:
            s, e = span[tid]
            cache[tid] = M.rasterise_track(
                g["xs"][s:e], g["ys"][s:e], g["h"][s:e], g["w"][s] * scale, g["l"][s] * scale, t_all[s:e], pc.cell_m
            )
        return cache[tid]

    agg = pt.groupby("pair", sort=True).agg(
        ia=("ia", "first"),
        ib=("ib", "first"),
        kmin=("k", "min"),
        kmax=("k", "max"),
        ang=("ang", lambda s: s.quantile(0.9)),
    )
    out = {
        "pair": agg.index.to_numpy(),
        "pet_s": np.full(len(agg), np.inf),
        "pet_lo": np.full(len(agg), np.nan),
        "pet_hi": np.full(len(agg), np.nan),
    }
    skipped_following = outside = 0
    for i in np.argsort(agg["kmin"].to_numpy(), kind="stable"):
        row = agg.iloc[i]
        if row["ang"] < pc.following_angle_deg and not pc.include_following:
            skipped_following += 1
            continue
        ta, tb = int(ids[int(row["ia"])]), int(ids[int(row["ib"])])
        pet, lo, hi = M.pet_from_rasters(raster(ta), raster(tb), dt, pc.max_s, pc.sample_correction)
        if np.isfinite(pet) and (lo < row["kmin"] * dt - pc.window_pad_s or hi > row["kmax"] * dt + pc.window_pad_s):
            outside += 1
            continue
        out["pet_s"][i], out["pet_lo"][i], out["pet_hi"][i] = pet, lo, hi
        if len(cache) > 4000:  # bound memory on long sites: drop rasters that ended long ago
            now = row["kmin"] * dt - 120.0
            for tid in [t for t, r in cache.items() if r.last.size and r.last.max() < now]:
                del cache[tid]
    res = pd.DataFrame(out)
    res.attrs["stats"] = {
        "pairs": len(agg),
        "skipped_following": skipped_following,
        "pet_outside_window": outside,
        "pairs_with_pet": int(np.isfinite(res["pet_s"]).sum()),
    }
    return res


def merge_steps(
    pair: np.ndarray, k: np.ndarray, merge_gap_s: float, dt: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Group flagged (pair, k) steps into events: same pair and consecutive flags no more than
    `merge_gap_s` apart. Input must be sorted by (pair, k) and unique. Returns (pair, k_start, k_end) per event."""
    if len(pair) == 0:
        e = np.array([], dtype=np.int64)
        return e, e, e
    new = np.r_[True, (pair[1:] != pair[:-1]) | ((k[1:] - k[:-1]) * dt > merge_gap_s + 1e-9)]
    start = np.flatnonzero(new)
    end = np.r_[start[1:], len(pair)] - 1
    return pair[start], k[start], k[end]


def conflict_type(ang, ha, hb, dx, dy, la, lb, cfg: Config) -> np.ndarray:
    """Taxonomy at the reference timestep from the approach angle and the relative position.

    angle >= crossing_max: opposing; >= merging_max: crossing; >= same_direction_max: merging_diverging.
    Below that (same direction): side_by_side if the footprints overlap along the mean travel direction
    (|longitudinal centre offset| <= (l_a + l_b) / 2), else following (one behind the other).
    (dx, dy) is b's centre minus a's; la, lb are footprint lengths.
    """
    t = cfg.conflicts.types
    ex, ey = np.cos(ha) + np.cos(hb), np.sin(ha) + np.sin(hb)
    norm = np.maximum(np.hypot(ex, ey), 1e-12)
    lon = (dx * ex + dy * ey) / norm
    same = np.where(np.abs(lon) <= (np.asarray(la) + np.asarray(lb)) / 2, "side_by_side", "following")
    return np.where(
        ang >= t.crossing_max_deg,
        "opposing",
        np.where(
            ang >= t.merging_max_deg, "crossing", np.where(ang >= t.same_direction_max_deg, "merging_diverging", same)
        ),
    )


def event_id(site: str, a_id: int, b_id: int, t_start: float) -> str:
    """Stable id: hash of site, the two track ids (sorted) and t_start rounded to 0.1 s."""
    lo, hi = sorted((int(a_id), int(b_id)))
    return hashlib.blake2b(f"{site}|{lo}|{hi}|{t_start:.1f}".encode(), digest_size=6).hexdigest()


def build_events(
    kin: pd.DataFrame,
    pt: pd.DataFrame,
    pet: pd.DataFrame,
    cfg: Config,
    site: str,
    suspect_ids: Iterable[int] = (),
    dt: float = 0.1,
) -> pd.DataFrame:
    cc = cfg.conflicts
    g = _arrays(kin)
    if len(pt) == 0:
        return pd.DataFrame({c: [] for c in EVENT_COLUMNS})
    pair_pet_s = pet["pet_s"].to_numpy()
    flagged = (
        (pt["ttc"].to_numpy() <= cc.ttc_minor_s)
        | (pt["drac"].to_numpy() >= cc.drac_threshold_ms2)
        | pt["close_pass"].to_numpy()
    )
    fp, fk = pt["pair"].to_numpy()[flagged].astype(np.int64), pt["k"].to_numpy()[flagged].astype(np.int64)
    # PET intervals also count as conflicting time
    sel = np.flatnonzero(pair_pet_s <= cc.pet_minor_s)
    extra_p, extra_k = [], []
    for i in sel:
        k0 = math.ceil(pet["pet_lo"].iat[i] / dt - 1e-6)
        k1 = max(math.floor(pet["pet_hi"].iat[i] / dt + 1e-6), k0)
        extra_k.append(np.arange(k0, k1 + 1))
        extra_p.append(np.full(k1 - k0 + 1, pet["pair"].iat[i]))
    if extra_k:
        fp, fk = np.r_[fp, np.concatenate(extra_p)], np.r_[fk, np.concatenate(extra_k)]
    key = np.unique(fp * _KEY + fk)
    ev_pair, ev_k0, ev_k1 = merge_steps(key // _KEY, key % _KEY, cc.merge_gap_s, dt)
    n_ev = len(ev_pair)
    if n_ev == 0:
        return pd.DataFrame({c: [] for c in EVENT_COLUMNS})

    # attach pair-timestep rows to events (rows are sorted by (pair, k), events by the same key)
    ck = pt["pair"].to_numpy().astype(np.int64) * _KEY + pt["k"].to_numpy()
    es, ee = ev_pair * _KEY + ev_k0, ev_pair * _KEY + ev_k1
    lab = np.searchsorted(es, ck, side="right") - 1
    inside = (lab >= 0) & (ck <= ee[np.clip(lab, 0, n_ev - 1)])
    rows = np.flatnonzero(inside)
    labels = lab[rows]
    ttc, gap = pt["ttc"].to_numpy(), pt["gap"].to_numpy()
    o = np.lexsort((pt["k"].to_numpy()[rows], gap[rows], ttc[rows], labels))
    rows_s, labels_s = rows[o], labels[o]
    first = np.r_[True, labels_s[1:] != labels_s[:-1]]
    ref = np.full(n_ev, -1, dtype=np.int64)
    ref[labels_s[first]] = rows_s[first]
    # reductions over each event's rows
    agg = (
        pd.DataFrame(
            {
                "lab": labels,
                "ttc": ttc[rows],
                "drac": pt["drac"].to_numpy()[rows],
                "lat": pt["lat"].to_numpy()[rows],
                "gap": gap[rows],
                "held": pt["held"].to_numpy()[rows],
            }
        )
        .groupby("lab")
        .agg(ttc=("ttc", "min"), drac=("drac", "max"), lat=("lat", "min"), gap=("gap", "min"), held=("held", "any"))
    )
    ttc_min, drac_max, lat_min = np.full(n_ev, np.inf), np.zeros(n_ev), np.full(n_ev, np.inf)
    gap_min, held_any = np.full(n_ev, np.inf), np.zeros(n_ev, dtype=bool)
    ttc_min[agg.index], drac_max[agg.index], lat_min[agg.index] = agg["ttc"], agg["drac"], agg["lat"]
    gap_min[agg.index], held_any[agg.index] = agg["gap"], agg["held"]

    # events with no pair-timestep inside their window (PET interval after one vehicle's track ended):
    # fall back to the pair's nearest record in time
    for e in np.flatnonzero(ref < 0):
        lo = np.searchsorted(ck, ev_pair[e] * _KEY)
        hi = np.searchsorted(ck, ev_pair[e] * _KEY + _KEY)
        mid = 0.5 * (ev_k0[e] + ev_k1[e])
        r = lo + int(np.argmin(np.abs(pt["k"].to_numpy()[lo:hi] - mid)))
        ref[e] = r
        ttc_min[e], drac_max[e], lat_min[e] = ttc[r], pt["drac"].iat[r], pt["lat"].iat[r]
        gap_min[e], held_any[e] = gap[r], bool(pt["held"].iat[r])

    ia, ib = pt["ia"].to_numpy()[ref], pt["ib"].to_numpy()[ref]
    t_start, t_end = ev_k0 * dt, ev_k1 * dt
    pet_row = np.searchsorted(pet["pair"].to_numpy(), ev_pair)
    pet_val = pair_pet_s[pet_row]
    pet_lo, pet_hi = pet["pet_lo"].to_numpy()[pet_row], pet["pet_hi"].to_numpy()[pet_row]
    pad = cfg.metrics.pet.window_pad_s
    pet_ok = np.isfinite(pet_val) & (pet_lo >= t_start - pad) & (pet_hi <= t_end + pad)
    pet_s = np.where(pet_ok, pet_val, np.inf)

    ha, hb = g["h"][ia], g["h"][ib]
    ang = pt["ang"].to_numpy()[ref].astype(float)
    scale = cfg.metrics.footprint_scale
    ctype = conflict_type(
        ang, ha, hb, g["xs"][ib] - g["xs"][ia], g["ys"][ib] - g["ys"][ia], g["l"][ia] * scale, g["l"][ib] * scale, cfg
    )
    vt = kin["vtype"].to_numpy(object)
    a_type, b_type = vt[ia], vt[ib]
    sev = cc.severity
    serious = (ttc_min < sev.serious_ttc_s) | (pet_s < sev.serious_pet_s)
    moderate = (ttc_min < sev.moderate_ttc_s) | (pet_s < sev.moderate_pet_s)
    severity = np.where(serious, "serious", np.where(moderate, "moderate", "minor"))

    # data-driven thresholds: percentiles of the site's own event TTC_min over finite POSITIVE values
    # (TTC 0 means overlapping footprints, an artefact of class-default sizes; it would collapse the
    # percentiles to 0). Zero-TTC events are still "serious" because 0 <= any threshold.
    sev_dd, p_serious, p_moderate = data_driven_severity(ttc_min, cc.percentiles)

    ids = g["id"]
    suspects = set(int(s) for s in suspect_ids)
    k_row = {tid: (e - s) * dt for tid, (s, e) in _track_spans(ids).items()}
    flags = []
    for e in range(n_ev):
        f = []
        if g["stationary"][ia[e]] or g["stationary"][ib[e]]:
            f.append("stationary_involved")
        if k_row[int(ids[ia[e]])] < cc.short_track_s or k_row[int(ids[ib[e]])] < cc.short_track_s:
            f.append("short_track")
        if int(ids[ia[e]]) in suspects or int(ids[ib[e]]) in suspects:
            f.append("possible_id_switch")
        if held_any[e]:
            f.append("heading_derived")
        if gap_min[e] <= 0:
            f.append("footprints_overlap")
        flags.append(f)

    t_ref = pt["k"].to_numpy()[ref] * dt
    ev = pd.DataFrame(
        {
            "conflict_id": [event_id(site, ids[ia[e]], ids[ib[e]], t_start[e]) for e in range(n_ev)],
            "site": site,
            "t_start": t_start,
            "t_end": t_end,
            "a_id": ids[ia].astype(np.int64),
            "b_id": ids[ib].astype(np.int64),
            "a_type": a_type,
            "b_type": b_type,
            "involves_two_wheeler": (a_type == "two_wheeler") | (b_type == "two_wheeler"),
            "involves_pedestrian_or_bicycle": np.isin(a_type, ["pedestrian", "bicycle"])
            | np.isin(b_type, ["pedestrian", "bicycle"]),
            "ttc_min_s": ttc_min,
            "t_at_ttc_min": t_ref,
            "pet_s": pet_s,
            "drac_max_ms2": drac_max,
            "lateral_clearance_min_m": lat_min,
            "rel_speed_at_ttc_min_ms": pt["rel_speed"].to_numpy()[ref].astype(float),
            "approach_angle_deg": ang,
            "x": 0.5 * (g["xs"][ia] + g["xs"][ib]),
            "y": 0.5 * (g["ys"][ia] + g["ys"][ib]),
            "conflict_type": ctype,
            "severity": severity,
            "severity_data_driven": sev_dd,
            "gap_min_m": gap_min,
            "quality_flags": flags,
        }
    )
    ev = ev.sort_values(["t_start", "a_id", "b_id"], kind="stable").reset_index(drop=True)[EVENT_COLUMNS]
    ev.attrs["percentile_thresholds"] = {
        "percentiles": list(cc.percentiles),
        "serious_ttc_s": float(p_serious),
        "moderate_ttc_s": float(p_moderate),
    }
    return ev


def data_driven_severity(ttc_min: np.ndarray, percentiles) -> tuple[np.ndarray, float, float]:
    """Severity from the site's own percentiles of event TTC_min over finite POSITIVE values."""
    ttc_min = np.asarray(ttc_min, float)
    finite = np.isfinite(ttc_min)
    pos = finite & (ttc_min > 0)
    p_serious, p_moderate = np.percentile(ttc_min[pos], percentiles) if pos.any() else (np.nan, np.nan)
    sev = np.where(
        finite & (ttc_min <= p_serious), "serious", np.where(finite & (ttc_min <= p_moderate), "moderate", "minor")
    )
    return sev, float(p_serious), float(p_moderate)


def _track_spans(ids: np.ndarray) -> dict[int, tuple[int, int]]:
    cut = np.flatnonzero(np.diff(ids)) + 1
    return {int(ids[s]): (s, e) for s, e in zip(np.r_[0, cut], np.r_[cut, len(ids)], strict=True)}


def detect_conflicts(
    tracks: pd.DataFrame,
    config: Config | None = None,
    site: str | None = None,
    suspect_ids: Iterable[int] | None = None,
) -> pd.DataFrame:
    """Tidy `tracks` (Part 1) -> events table, one row per pair encounter. Deterministic.

    `site` and `suspect_ids` default to what load_tracks stored in tracks.attrs["site"]. Run summary
    (pair counts, PET stats, data-driven thresholds) is in events.attrs["summary"].
    """
    cfg = config or load_config()
    dt = cfg.resample.dt
    meta = tracks.attrs.get("site", {})
    site = site if site is not None else meta.get("site", "")
    if suspect_ids is None:
        suspect_ids = meta.get("quality", {}).get("id_switches", {}).get("track_ids", [])
    suspect_ids = list(suspect_ids)
    validate_tracks(tracks, dt)
    cc = cfg.conflicts
    t0, t1 = float(tracks["t"].min()), float(tracks["t"].max())
    # kinematics always on whole tracks: a held heading or a stationary state depends on earlier motion
    kin = add_kinematics(tracks, cfg.kinematics, dt)
    if cc.detect_chunk_s and t1 - t0 > cc.detect_chunk_s:
        return _detect_chunked(kin, cfg, site, suspect_ids, t0, t1)
    return _detect_once(kin, cfg, site, suspect_ids)


def _detect_chunked(kin, cfg: Config, site: str, suspect_ids: list, t0: float, t1: float) -> pd.DataFrame:
    """Pairs, metrics and events in time windows of detect_chunk_s with detect_overlap_s of context on both
    sides (kinematics come from whole tracks). An event belongs to the window whose core holds its t_start.
    Bounds memory on dense sites. Same events as one pass unless an encounter outlasts the overlap (then
    its t_end is cut); data-driven severity is re-computed over the whole site."""
    cc, dt = cfg.conflicts, cfg.resample.dt
    t = kin["t"].to_numpy()
    parts, summaries = [], []
    for c0 in np.arange(t0, t1 + dt / 2, cc.detect_chunk_s):
        c1 = c0 + cc.detect_chunk_s
        sub = kin[(t >= c0 - cc.detect_overlap_s) & (t < c1 + cc.detect_overlap_s)].reset_index(drop=True)
        if sub.empty:
            continue
        ev = _detect_once(sub, cfg, site, suspect_ids)
        summaries.append(ev.attrs.get("summary", {}))
        last = c1 >= t1
        keep = (ev["t_start"] >= c0 - 1e-9) & ((ev["t_start"] < c1 - 1e-9) | last)
        parts.append(ev[keep.to_numpy(bool)])
    events = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame({c: [] for c in EVENT_COLUMNS})
    events = events.sort_values(["t_start", "a_id", "b_id"], kind="stable").reset_index(drop=True)
    sev_dd, ps, pm = data_driven_severity(events["ttc_min_s"].to_numpy(float), cc.percentiles)
    events["severity_data_driven"] = sev_dd
    thresholds = {"percentiles": list(cc.percentiles), "serious_ttc_s": ps, "moderate_ttc_s": pm}

    def total(key):
        out: dict = {}
        for sm in summaries:
            for k, v in sm.get(key, {}).items():
                out[k] = out.get(k, 0) + v
        return out

    events.attrs["percentile_thresholds"] = thresholds
    events.attrs["summary"] = {
        "pairs": total("pairs"),
        "pet": total("pet"),
        "n_pair_timesteps": sum(sm.get("n_pair_timesteps", 0) for sm in summaries),
        "n_events": len(events),
        "duration_s": t1 - t0,
        "percentile_thresholds": thresholds,
        "chunks": {
            "n": len(summaries),
            "chunk_s": cc.detect_chunk_s,
            "overlap_s": cc.detect_overlap_s,
            "note": "pair counts are summed over windows, so pairs in the overlaps count twice",
        },
    }
    return events


def _detect_once(kin: pd.DataFrame, cfg: Config, site: str, suspect_ids: list) -> pd.DataFrame:
    dt = cfg.resample.dt
    ps = generate_pairs(kin, cfg.pairs, suspect_ids, dt)
    pt = pair_metrics(kin, ps.ia, ps.ib, cfg)
    pet = pair_pet(kin, pt, cfg, dt) if len(pt) else pd.DataFrame({"pair": [], "pet_s": [], "pet_lo": [], "pet_hi": []})
    events = build_events(kin, pt, pet, cfg, site, suspect_ids, dt)
    events.attrs["summary"] = {
        "pairs": ps.stats,
        "pet": pet.attrs.get("stats", {}),
        "n_pair_timesteps": len(pt),
        "n_events": len(events),
        "duration_s": float(kin["t"].max() - kin["t"].min()),
        "percentile_thresholds": events.attrs.get("percentile_thresholds", {}),
    }
    return events


def _peak_memory_mb() -> float:
    try:
        import psutil

        info = psutil.Process().memory_info()
        return getattr(info, "peak_wset", info.rss) / 1e6
    except ImportError:
        try:
            import resource

            return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3
        except ImportError:
            return float("nan")


def summarise(events: pd.DataFrame, tracks: pd.DataFrame, runtime_s: float) -> str:
    """Plain-text run summary for the CLI."""
    s = events.attrs.get("summary", {})
    hours = max(s.get("duration_s", 0.0), 1e-9) / 3600
    n = len(events)

    def share(mask) -> str:
        return f"{int(mask.sum())} ({mask.mean():.1%})" if n else "0"

    levels = ["serious", "moderate", "minor"]
    sev = pd.DataFrame(
        {
            "literature": events["severity"].value_counts().reindex(levels, fill_value=0),
            "data_driven": events["severity_data_driven"].value_counts().reindex(levels, fill_value=0),
        }
    )
    pt = s.get("percentile_thresholds", {})
    overlap = events["quality_flags"].map(lambda f: "footprints_overlap" in f) if n else pd.Series(dtype=bool)
    site = tracks.attrs.get("site", {}).get("site", "")
    lines = [
        f"site {site}: {tracks['track_id'].nunique()} tracks, {hours:.2f} h of video",
        f"events: {n}  ({n / hours:.1f} per hour)",
        f"  involving a two-wheeler: {share(events['involves_two_wheeler'])}",
        f"  involving a pedestrian or bicycle: {share(events['involves_pedestrian_or_bicycle'])}",
        f"  with footprints overlapping at some point: {share(overlap)}",
        f"  finite TTC: {share(np.isfinite(events['ttc_min_s']))}   finite PET: {share(np.isfinite(events['pet_s']))}",
        "by severity:",
        sev.to_string(),
        f"  data-driven TTC thresholds: p{pt.get('percentiles')} = "
        f"{pt.get('serious_ttc_s', float('nan')):.2f} s, {pt.get('moderate_ttc_s', float('nan')):.2f} s",
        "by conflict_type:",
        events["conflict_type"].value_counts().to_string() if n else "  (none)",
        f"pairs: {s.get('pairs')}",
        f"pet: {s.get('pet')}",
        f"runtime {runtime_s:.1f} s   peak memory {_peak_memory_mb():.0f} MB",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    from nearmiss.io import load_tracks

    ap = argparse.ArgumentParser(
        description="Detect near-miss conflicts in a trajectory CSV and write an events table."
    )
    ap.add_argument("--site", required=True)
    ap.add_argument("--data", type=Path, required=True, help="directory with the site CSV (or the CSV itself)")
    ap.add_argument("--out", type=Path, required=True, help="events.parquet path; a .csv is written beside it")
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--all-pairs", action="store_true", help="include pairs without a two-wheeler")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    cfg = load_config(args.config)
    if args.all_pairs:
        cfg = cfg.with_overrides({"pairs": {"all_pairs": True}})
    csvs = [args.data] if args.data.is_file() else sorted(args.data.glob("*.csv"))
    if len(csvs) != 1:
        sys.exit(f"expected exactly one CSV under {args.data}, found {len(csvs)}; pass the file path")
    t0 = time.perf_counter()
    tracks = load_tracks(csvs[0], cfg, args.site)
    events = detect_conflicts(tracks, cfg)
    runtime = time.perf_counter() - t0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    try:
        events.to_parquet(args.out, index=False)
    except ImportError:
        print("pyarrow not installed: parquet skipped (pip install pyarrow)", file=sys.stderr)
    csv_out = events.assign(quality_flags=events["quality_flags"].map("|".join))
    csv_out.to_csv(args.out.with_suffix(".csv"), index=False)
    print(summarise(events, tracks, runtime))


if __name__ == "__main__":
    main()
