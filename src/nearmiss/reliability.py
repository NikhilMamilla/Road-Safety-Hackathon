"""Sampling reliability from the recording itself: block bootstrap, split-half, minutes-needed curve.

Time is cut into blocks of `block_s` (by event t_start; two-wheeler tracks by their first timestamp).
Blocks are the resampling unit, so short-range dependence inside a minute is kept. Every random draw uses
the configured seed. Single recordings of under about an hour cannot show day-to-day variation: these
intervals describe the sampling noise of THIS recording only.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

from nearmiss.config import Config
from nearmiss.exposure import SERIOUS_MODERATE, is_close_pass
from nearmiss.hotspots import Grid, severity_weight


def _ci(a: np.ndarray) -> list[float | None]:
    a = a[np.isfinite(a)]
    return [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))] if a.size else [None, None]


def block_tables(events: pd.DataFrame, tracks: pd.DataFrame, cfg: Config, grid: Grid):
    """Per-block totals and the block x cell score matrix of the headline events."""
    rc = cfg.reliability
    t0, t1 = float(tracks["t"].min()), float(tracks["t"].max())
    nb = max(1, math.ceil((t1 - t0) / rc.block_s - 1e-9))
    dur = np.full(nb, rc.block_s)
    dur[-1] = (t1 - t0) - rc.block_s * (nb - 1) or rc.block_s
    ev = events[events["involves_two_wheeler"].to_numpy(bool)]
    eb = np.clip(((ev["t_start"].to_numpy(float) - t0) // rc.block_s).astype(int), 0, nb - 1)
    first = tracks.groupby("track_id", sort=True).agg(t=("t", "min"), vtype=("vtype", "first"))
    tw_first = first.loc[first["vtype"] == "two_wheeler", "t"].to_numpy(float)
    tb = np.clip(((tw_first - t0) // rc.block_s).astype(int), 0, nb - 1)
    per = pd.DataFrame(
        {
            "events": np.bincount(eb, minlength=nb),
            "sm": np.bincount(eb, weights=ev["severity"].isin(SERIOUS_MODERATE).to_numpy(float), minlength=nb),
            "close": np.bincount(eb, weights=is_close_pass(ev, cfg.metrics.lateral.close_pass_lateral_m), minlength=nb),
            "tw": np.bincount(tb, minlength=nb),
            "dur": dur,
        }
    )
    cell = grid.index(ev["x"], ev["y"])
    cells = np.unique(cell)
    S = np.zeros((nb, cells.size))
    np.add.at(S, (eb, np.searchsorted(cells, cell)), severity_weight(ev, cfg.hotspots.weights))
    counts = np.bincount(np.searchsorted(cells, cell), minlength=cells.size)
    return per, cells, S, counts


def _ranks(scores: np.ndarray) -> np.ndarray:
    """Rank 1 = highest per row; ties by column order (cells are sorted by id, so deterministic)."""
    order = np.argsort(-scores, axis=-1, kind="stable")
    r = np.empty_like(order)
    np.put_along_axis(r, order, np.arange(1, scores.shape[-1] + 1)[None, :].repeat(scores.shape[0], 0), axis=-1)
    return r


def _top(scores: np.ndarray, k: int) -> set:
    pos = np.flatnonzero(scores > 0)
    return set(pos[np.argsort(-scores[pos], kind="stable")][:k])


def reliability(events: pd.DataFrame, tracks: pd.DataFrame, cfg: Config, grid: Grid | None = None) -> dict:
    rc = cfg.reliability
    grid = grid or Grid.from_tracks(tracks, cfg.hotspots.cell_m)
    rng = np.random.default_rng(rc.seed)
    per, cells, S, counts = block_tables(events, tracks, cfg, grid)
    nb = len(per)

    # --- block bootstrap
    draw = rng.integers(0, nb, size=(rc.n_boot, nb))
    M = np.zeros((rc.n_boot, nb))
    np.add.at(M, (np.arange(rc.n_boot)[:, None], draw), 1.0)
    tot = {c: M @ per[c].to_numpy(float) for c in per.columns}
    with np.errstate(divide="ignore", invalid="ignore"):
        eph = 3600 * tot["events"] / tot["dur"]
        smr = 1000 * tot["sm"] / tot["tw"]
        cpr = 1000 * tot["close"] / tot["tw"]
    full_rank = _ranks(S.sum(0)[None, :])[0] if cells.size else np.array([], int)
    hot = []
    if cells.size:
        boot_rank = _ranks(M @ S)
        for j in np.argsort(full_rank)[: 2 * rc.top_k]:
            r = boot_rank[:, j]
            ix, iy = divmod(int(cells[j]), grid.ny)
            hot.append(
                {
                    "ix": ix,
                    "iy": iy,
                    "x_min": grid.x0 + ix * grid.cell,
                    "y_min": grid.y0 + iy * grid.cell,
                    "rank": int(full_rank[j]),
                    "rank_ci95": [float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))],
                    "p_in_top_k": float((r <= rc.top_k).mean()),
                }
            )

    # --- split-half
    elig = counts >= rc.min_cell_events
    rhos, overl = [], []
    for _ in range(rc.n_split if nb >= 2 else 0):
        p = rng.permutation(nb)
        a, b = S[p[: nb // 2]].sum(0), S[p[nb // 2 :]].sum(0)
        if elig.sum() >= 3 and np.ptp(a[elig]) > 0 and np.ptp(b[elig]) > 0:
            rhos.append(stats.spearmanr(a[elig], b[elig]).statistic)
        ta = _top(a, rc.top_k)
        if ta:
            overl.append(len(ta & _top(b, rc.top_k)) / min(rc.top_k, len(ta)))
    rho = np.asarray(rhos, float)
    r_mean = float(rho.mean()) if rho.size else None

    # --- minutes needed: top-k overlap between two DISJOINT random sets of m blocks
    curve = []
    for m in range(1, nb // 2 + 1):
        ov = []
        for _ in range(rc.n_minutes_draws):
            p = rng.permutation(nb)
            ta = _top(S[p[:m]].sum(0), rc.top_k)
            if ta:
                ov.append(len(ta & _top(S[p[m : 2 * m]].sum(0), rc.top_k)) / min(rc.top_k, len(ta)))
        curve.append({"minutes": m * rc.block_s / 60, "mean_top_k_overlap": float(np.mean(ov)) if ov else None})
    reached = next(
        (
            c["minutes"]
            for c in curve
            if c["mean_top_k_overlap"] is not None and c["mean_top_k_overlap"] >= rc.target_overlap
        ),
        None,
    )
    minutes = per["dur"].sum() / 60
    return {
        "block_s": rc.block_s,
        "n_blocks": nb,
        "recording_minutes": float(minutes),
        "seed": rc.seed,
        "n_boot": rc.n_boot,
        "rates": {
            "events_per_hour": {"value": float(3600 * per["events"].sum() / per["dur"].sum()), "ci95": _ci(eph)},
            "serious_moderate_per_1000_two_wheelers": {
                "value": float(1000 * per["sm"].sum() / per["tw"].sum()) if per["tw"].sum() else None,
                "ci95": _ci(smr),
            },
            "close_passes_per_1000_two_wheelers": {
                "value": float(1000 * per["close"].sum() / per["tw"].sum()) if per["tw"].sum() else None,
                "ci95": _ci(cpr),
            },
        },
        "hotspot_rank_ci": hot,
        "split_half": {
            "n_split": rc.n_split,
            "n_cells": int(elig.sum()),
            "spearman_mean": r_mean,
            "spearman_p5_p95": [float(np.percentile(rho, 5)), float(np.percentile(rho, 95))] if rho.size else None,
            # only meaningful for a positive split-half correlation
            "spearman_brown_full_length": (2 * r_mean / (1 + r_mean)) if r_mean is not None and r_mean > 0 else None,
            "top_k_overlap_mean": float(np.mean(overl)) if overl else None,
        },
        "minutes_needed": {
            "target_mean_top_k_overlap": rc.target_overlap,
            "top_k": rc.top_k,
            "curve": curve,
            "minutes_to_target": reached,
            "statement": (
                f"This recording is {minutes:.0f} min long, so independent sub-recordings can be compared only up to "
                f"{nb // 2 * rc.block_s / 60:.0f} min each. "
                + (
                    f"Two independent {reached:g}-min samples agree on {rc.target_overlap:.0%} of the top-{rc.top_k} "
                    "cells on average."
                    if reached is not None
                    else f"The target agreement ({rc.target_overlap:.0%} of the top-{rc.top_k}) was NOT reached within "
                    "that length; a longer recording would be needed and how much longer cannot be measured here."
                )
                + " Each site is one recording of unknown time of day: no day-to-day or peak/off-peak "
                "variation is captured."
            ),
        },
    }
