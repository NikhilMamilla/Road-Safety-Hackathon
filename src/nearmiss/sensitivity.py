"""Robustness suite: does the hotspot RANKING survive changes to the assumptions?

Each variant re-runs conflict detection (two-wheeler pairs only, which leaves the headline events unchanged)
with one assumption changed, except the TTC-threshold variants, which re-classify the baseline events
(the event set is gated by conflicts.ttc_minor_s, which those variants do not move). Compared with the
baseline: event counts by severity, Kendall tau and Spearman rho of the hotspot cell scores (cells with at
least `min_cell_events` baseline headline events) and the overlap of the top-k cells.

Runs are cached per variant (parquet) under `cache_dir`, keyed by the config hash and time slice, so an
interrupted run resumes where it stopped.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from nearmiss.config import Config
from nearmiss.conflicts import detect_conflicts
from nearmiss.hotspots import Grid, cell_scores, rank_desc

log = logging.getLogger(__name__)
LEVELS = ("serious", "moderate", "minor")


@dataclass(frozen=True)
class Variant:
    name: str
    kind: str  # baseline | footprint_scale | smoothing | noise | ttc_threshold | tw_width
    value: float
    overrides: dict = field(default_factory=dict)
    noise_sigma: float = 0.0
    ttc_factor: float = 1.0
    tw_width: float = 1.0  # multiplies the width of two-wheelers only; other classes keep their default


def variants(cfg: Config) -> list[Variant]:
    sc = cfg.sensitivity
    out = [Variant("baseline", "baseline", 1.0)]
    out += [
        Variant(f"footprint_scale_{s:g}", "footprint_scale", s, {"metrics": {"footprint_scale": s}})
        for s in sc.footprint_scales
        if s != 1.0
    ]
    w = cfg.kinematics.window_s
    out += [
        Variant(f"smoothing_x{f:g}", "smoothing", f, {"kinematics": {"window_s": w * f}})
        for f in sc.smoothing_factors
        if f != 1.0
    ]
    out += [Variant(f"noise_{s:g}m", "noise", s, noise_sigma=s) for s in sc.noise_sigma_m]
    out += [Variant(f"ttc_thresholds_x{f:g}", "ttc_threshold", f, ttc_factor=f) for f in sc.ttc_threshold_factors]
    return out


def tw_width_variants(factors) -> list[Variant]:
    """Baseline plus one variant per two-wheeler width factor (not part of the default suite)."""
    return [Variant("baseline", "baseline", 1.0)] + [
        Variant(f"tw_width_{f:g}", "tw_width", f, tw_width=f) for f in factors if f != 1.0
    ]


def scale_tw_width(tracks: pd.DataFrame, factor: float) -> pd.DataFrame:
    out = tracks.copy()
    tw = out["vtype"].to_numpy() == "two_wheeler"
    out.loc[tw, "w"] = out.loc[tw, "w"] * factor
    out.attrs = tracks.attrs
    return out


def config_hash(cfg: Config) -> str:
    return hashlib.sha256(cfg.model_dump_json().encode()).hexdigest()[:16]


def time_slice(tracks: pd.DataFrame, seconds: float | None) -> pd.DataFrame:
    """The first `seconds` of the recording (all tracks clipped to it); attrs are kept."""
    if not seconds:
        return tracks
    out = tracks[tracks["t"] <= tracks["t"].min() + seconds].reset_index(drop=True)
    out.attrs = tracks.attrs
    return out


def add_noise(tracks: pd.DataFrame, sigma: float, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    out = tracks.copy()
    out["x"] = out["x"] + rng.normal(0.0, sigma, len(out))
    out["y"] = out["y"] + rng.normal(0.0, sigma, len(out))
    out.attrs = tracks.attrs
    return out


def reclassify(events: pd.DataFrame, cfg: Config, factor: float) -> pd.DataFrame:
    """Literature severity with both TTC thresholds multiplied by `factor` (PET thresholds unchanged)."""
    s = cfg.conflicts.severity
    ttc, pet = events["ttc_min_s"].to_numpy(float), events["pet_s"].to_numpy(float)
    serious = (ttc < s.serious_ttc_s * factor) | (pet < s.serious_pet_s)
    moderate = (ttc < s.moderate_ttc_s * factor) | (pet < s.moderate_pet_s)
    return events.assign(severity=np.where(serious, "serious", np.where(moderate, "moderate", "minor")))


def run_variant(tracks: pd.DataFrame, cfg: Config, v: Variant, baseline: pd.DataFrame | None, seed: int):
    """Headline (two-wheeler) events under variant `v`."""
    if v.kind == "ttc_threshold":
        return reclassify(baseline, cfg, v.ttc_factor)
    vcfg = cfg.with_overrides({"pairs": {"all_pairs": False}, **v.overrides})
    tr = add_noise(tracks, v.noise_sigma, seed) if v.noise_sigma else tracks
    tr = scale_tw_width(tr, v.tw_width) if v.tw_width != 1.0 else tr
    ev = detect_conflicts(tr, vcfg)
    return ev[ev["involves_two_wheeler"].to_numpy(bool)].reset_index(drop=True)


def top_k(scores: pd.Series, k: int) -> set:
    s = scores[scores > 0]
    return set(rank_desc(s).sort_values().index[:k])


def compare(base: pd.Series, var: pd.Series, eligible: pd.Index, k: int) -> dict:
    """Rank agreement of cell scores (variant cells missing = score 0)."""
    b, v = base.reindex(eligible, fill_value=0.0), var.reindex(eligible, fill_value=0.0)
    if len(eligible) >= 3 and b.nunique() > 1 and v.nunique() > 1:
        tau, rho = float(stats.kendalltau(b, v).statistic), float(stats.spearmanr(b, v).statistic)
    else:
        tau = rho = None
    tb, tv = top_k(base, k), top_k(var, k)
    kk = min(k, len(tb)) or 1
    b3 = sorted(tb, key=lambda c: -base[c])[:3]
    return {
        "n_cells_compared": int(len(eligible)),
        "kendall_tau": tau,
        "spearman_rho": rho,
        "top_k_overlap": len(tb & tv) / kk,
        "top3_in_variant_top_k": int(sum(c in tv for c in b3)),
        "top3_in_variant_top3": int(sum(c in set(sorted(tv, key=lambda c: -var.get(c, 0))[:3]) for c in b3)),
    }


def sensitivity(
    tracks: pd.DataFrame,
    cfg: Config,
    baseline_events: pd.DataFrame | None = None,
    time_slice_s: float | None = None,
    cache_dir: Path | None = None,
    only: list[str] | None = None,
    variant_list: list[Variant] | None = None,
) -> dict:
    """Run every variant (or those named in `only`) and compare it with the baseline. JSON-ready dict.

    `variant_list` replaces the default suite (it must start with the baseline), e.g. tw_width_variants().

    `baseline_events`: headline events of the unchanged config on these same tracks (re-computed if None or
    if a time slice is set). The hotspot grid is built from the (sliced) tracks so all variants share it.
    """
    sc = cfg.sensitivity
    tracks = time_slice(tracks, time_slice_s)
    if time_slice_s:
        baseline_events = None
    grid = Grid.from_tracks(tracks, cfg.hotspots.cell_m)
    w = cfg.hotspots.weights
    key = {"config": config_hash(cfg), "time_slice_s": time_slice_s, "n_rows": len(tracks)}
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)
        meta = cache_dir / "cache_key.json"
        if not meta.exists() or json.loads(meta.read_text()) != key:
            for f in cache_dir.glob("*.parquet"):
                f.unlink()
            meta.write_text(json.dumps(key))

    vs = variant_list or variants(cfg)
    runs: dict[str, pd.DataFrame] = {}
    timing: dict[str, float] = {}
    for i, v in enumerate(vs):
        if only and v.name not in only and v.kind != "baseline":
            continue
        path = cache_dir / f"{v.name}.parquet" if cache_dir else None
        t0 = time.perf_counter()
        if path and path.exists():
            ev = pd.read_parquet(path)
        elif v.kind == "baseline" and baseline_events is not None:
            ev = baseline_events[baseline_events["involves_two_wheeler"].to_numpy(bool)].reset_index(drop=True)
        else:
            ev = run_variant(tracks, cfg, v, runs.get("baseline"), sc.noise_seed + i)
            if path:
                ev.drop(columns=["quality_flags"]).to_parquet(path, index=False)
        timing[v.name] = round(time.perf_counter() - t0, 2)
        runs[v.name] = ev
        log.info("sensitivity %s: %d events (%.1f s)", v.name, len(ev), timing[v.name])

    base = runs["baseline"]
    base_scores = cell_scores(base, grid, w)
    counts = pd.Series(grid.index(base["x"], base["y"])).value_counts()
    eligible = counts.index[counts >= sc.min_cell_events].sort_values()
    top_cells = list(rank_desc(base_scores[base_scores > 0]).sort_values().index[: 2 * sc.top_k])
    rows, cell_series = [], {}
    for v in vs:
        if v.name not in runs:
            continue
        ev = runs[v.name]
        scores = cell_scores(ev, grid, w)
        sev = ev["severity"].value_counts().reindex(LEVELS, fill_value=0)
        cmp = compare(base_scores, scores, eligible, sc.top_k)
        stable = (
            cmp["kendall_tau"] is not None
            and cmp["kendall_tau"] >= sc.stable_tau
            and cmp["top_k_overlap"] >= sc.stable_top_k_overlap
        )
        rows.append(
            {
                "variant": v.name,
                "kind": v.kind,
                "value": v.value,
                "n_events": len(ev),
                "n_serious": int(sev["serious"]),
                "n_moderate": int(sev["moderate"]),
                "n_minor": int(sev["minor"]),
                **cmp,
                "ranking_stable": bool(stable) if v.kind != "baseline" else True,
                "runtime_s": timing[v.name],
            }
        )
        cell_series[v.name] = [float(scores.get(c, 0.0)) for c in top_cells]
    unstable = [r["variant"] for r in rows if not r["ranking_stable"]]
    ix, iy = np.divmod(np.asarray(top_cells, dtype=np.int64), grid.ny)
    return {
        "time_slice_s": time_slice_s,
        "duration_s": float(tracks["t"].max() - tracks["t"].min()),
        "population": "events involving a two-wheeler (headline)",
        "cell_m": grid.cell,
        "min_cell_events": sc.min_cell_events,
        "top_k": sc.top_k,
        "stability_rule": f"kendall_tau >= {sc.stable_tau} and top_k_overlap >= {sc.stable_top_k_overlap} "
        "(analyst choice)",
        "variants": rows,
        "verdict": "hotspot ranking stable under every variant"
        if not unstable
        else "hotspot ranking NOT stable under: " + ", ".join(unstable),
        "unstable_variants": unstable,
        "plot_data": {
            "cells": [{"ix": int(a), "iy": int(b)} for a, b in zip(ix, iy, strict=True)],
            "x_min": [grid.x0 + int(a) * grid.cell for a in ix],
            "y_min": [grid.y0 + int(b) * grid.cell for b in iy],
            "scores_by_variant": cell_series,
        },
    }
