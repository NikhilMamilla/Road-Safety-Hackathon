"""STRETCH: what if speeds above a cap were limited inside a zone? A model-based first-order estimate.

Each track keeps its path; inside the zone every movement faster than the cap is slowed to the cap by
stretching its time along the path, and the rest of the track is delayed by the time lost. Nobody else
reacts (no following, no rerouting, no change in volume), so interactions downstream of the zone are
shifted, not modelled. Conflict detection is then re-run on the changed tracks.

    python -m nearmiss.counterfactual --site DEL5 --cap-kmh 30 --zone 40 80 0 20

The output is labelled "model-based first-order estimate, not an observed effect" everywhere.
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from nearmiss import export as X
from nearmiss.config import Config, load_config
from nearmiss.conflicts import detect_conflicts
from nearmiss.exposure import SERIOUS_MODERATE
from nearmiss.schema import validate_tracks
from nearmiss.sensitivity import config_hash

log = logging.getLogger(__name__)
LABEL = "model-based first-order estimate, not an observed effect"


def cap_speeds(tracks: pd.DataFrame, zone: tuple[float, float, float, float], cap_ms: float, dt: float) -> pd.DataFrame:
    """Tracks with speed capped inside zone = (x_min, x_max, y_min, y_max), re-gridded to multiples of dt."""
    x0, x1, y0, y1 = zone
    parts = []
    for _, g in tracks.groupby("track_id", sort=True):
        t, x, y = g["t"].to_numpy(float), g["x"].to_numpy(float), g["y"].to_numpy(float)
        if len(t) < 2:
            parts.append(g)
            continue
        ds, sdt = np.hypot(np.diff(x), np.diff(y)), np.diff(t)
        mx, my = 0.5 * (x[1:] + x[:-1]), 0.5 * (y[1:] + y[:-1])
        inside = (mx >= x0) & (mx <= x1) & (my >= y0) & (my <= y1)
        fast = inside & (ds > cap_ms * sdt)
        if not fast.any():
            parts.append(g)
            continue
        new_dt = np.where(fast, ds / cap_ms, sdt)
        tn = t[0] + np.r_[0.0, np.cumsum(new_dt)]
        k = np.arange(int(np.ceil(tn[0] / dt - 1e-9)), int(np.floor(tn[-1] / dt + 1e-9)) + 1)
        tg = np.round(k * dt, 9)
        h = np.unwrap(g["heading_rad"].to_numpy(float))
        xg, yg = np.interp(tg, tn, x), np.interp(tg, tn, y)
        hg = np.interp(tg, tn, h)
        spd = np.hypot(np.gradient(xg, dt), np.gradient(yg, dt)) if len(tg) > 1 else np.zeros(len(tg))
        parts.append(
            pd.DataFrame(
                {
                    "track_id": g["track_id"].iat[0],
                    "vtype": g["vtype"].iat[0],
                    "w": g["w"].iat[0],
                    "l": g["l"].iat[0],
                    "t": tg,
                    "x": xg,
                    "y": yg,
                    "speed_ms": spd,
                    "heading_rad": np.arctan2(np.sin(hg), np.cos(hg)),
                }
            )
        )
    out = pd.concat(parts, ignore_index=True)[list(tracks.columns)]
    out = out.astype({"track_id": "int64"}).sort_values(["track_id", "t"], kind="stable").reset_index(drop=True)
    out.attrs = tracks.attrs
    return validate_tracks(out, dt)


def _sm_in(ev: pd.DataFrame, zone) -> tuple[int, int]:
    tw = ev[ev["involves_two_wheeler"].to_numpy(bool) & ev["severity"].isin(SERIOUS_MODERATE).to_numpy()]
    x0, x1, y0, y1 = zone
    inz = tw["x"].between(x0, x1) & tw["y"].between(y0, y1)
    return int(len(tw)), int(inz.sum())


def counterfactual(tracks: pd.DataFrame, cfg: Config, zone, cap_kmh: float, site: str = "") -> dict:
    """Serious+moderate two-wheeler events before/after capping speeds in `zone`. JSON-ready, labelled."""
    dt = cfg.resample.dt
    c2 = cfg.with_overrides({"pairs": {"all_pairs": False}})
    base = detect_conflicts(tracks, c2)
    capped = cap_speeds(tracks, zone, cap_kmh / 3.6, dt)
    after = detect_conflicts(capped, c2)
    (b_all, b_in), (a_all, a_in) = _sm_in(base, zone), _sm_in(after, zone)
    changed = (
        tracks.groupby("track_id")["t"].max().reindex(capped.groupby("track_id")["t"].max().index)
        != capped.groupby("track_id")["t"].max()
    )
    return {
        "schema_version": X.SCHEMA_VERSION,
        "site": site,
        "label": LABEL,
        "zone": {"x_min": zone[0], "x_max": zone[1], "y_min": zone[2], "y_max": zone[3]},
        "cap_kmh": cap_kmh,
        "n_tracks_slowed": int(changed.sum()),
        "serious_moderate_tw": {
            "observed_all": b_all,
            "counterfactual_all": a_all,
            "change_all": a_all - b_all,
            "observed_in_zone": b_in,
            "counterfactual_in_zone": a_in,
            "change_in_zone": a_in - b_in,
        },
        "assumptions": "Paths unchanged; only speeds above the cap inside the zone are reduced; later positions are "
        "delayed by the time lost; other road users do not react; volumes unchanged. Not validated.",
    }


# Top-hotspot scenarios. Module constants rather than config so the sensitivity cache key (a hash of the
# config) is unchanged; documented in docs/COUNTERFACTUAL.md.
CAP_FRACTIONS = (0.8, 0.6, 0.4)  # cap = fraction x p85 of observed speed in the top cell
FOOTPRINT_SCALES = (0.8, 1.0, 1.2)
ZONE_PAD_M = 10.0  # cap zone = top cell padded by this on every side
SUBSET_RADIUS_M = 30.0  # only tracks whose path comes this close to the zone are re-simulated
PRIMARY = (0.6, 1.0)  # (cap fraction, footprint scale) reported in the 1.0.0 single-scenario fields
CAP_DEFINITION = (
    "cap = fraction x the 85th percentile of instantaneous speed over every vehicle position (all classes, every "
    "0.1 s frame) inside the top-ranked 5 m hotspot cell; the cap applies to every vehicle inside the zone "
    f"(the cell padded by {ZONE_PAD_M:g} m on each side)"
)


def _near(tracks: pd.DataFrame, box, r: float) -> np.ndarray:
    """Track ids whose path comes within r metres of the axis-aligned box (x0, x1, y0, y1)."""
    x0, x1, y0, y1 = box
    dx = np.maximum(np.maximum(x0 - tracks["x"].to_numpy(), 0), tracks["x"].to_numpy() - x1)
    dy = np.maximum(np.maximum(y0 - tracks["y"].to_numpy(), 0), tracks["y"].to_numpy() - y1)
    return np.unique(tracks["track_id"].to_numpy()[np.hypot(dx, dy) <= r])


def _sm_tw(ev: pd.DataFrame) -> pd.DataFrame:
    return ev[ev["involves_two_wheeler"].to_numpy(bool) & ev["severity"].isin(SERIOUS_MODERATE).to_numpy()]


def _in(ev: pd.DataFrame, box) -> pd.DataFrame:
    x0, x1, y0, y1 = box
    return ev[ev["x"].between(x0, x1) & ev["y"].between(y0, y1)]


def _block_counts(ev: pd.DataFrame, t0: float, block_s: float, n_blocks: int) -> np.ndarray:
    b = np.clip(((ev["t_start"].to_numpy(float) - t0) // block_s).astype(int), 0, n_blocks - 1)
    return np.bincount(b, minlength=n_blocks)


def _boot_ci(base: np.ndarray, cf: np.ndarray, n_boot: int, seed: int) -> list[float]:
    """95% CI of sum(cf) - sum(base), resampling the same time blocks for both (paired)."""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(base), size=(n_boot, len(base)))
    d = cf[idx].sum(axis=1) - base[idx].sum(axis=1)
    return [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))]


def top_hotspot_counterfactual(
    tracks: pd.DataFrame,
    events: pd.DataFrame,
    cells: pd.DataFrame,
    cell_m: float,
    cfg: Config,
    site: str = "",
    checkpoint_dir: Path | None = None,
) -> dict:
    """Speed caps in the zone around the rank-1 hotspot cell, under footprint scales 0.8/1.0/1.2. JSON-ready.

    `events` are the pipeline's events (any pair set; only two-wheeler serious+moderate are counted), `cells`
    the hotspot table with x_min, y_min, rank. Detection is re-run only on tracks within SUBSET_RADIUS_M of the
    zone; `subset_check` compares the subset's baseline count in the cell with the full run's.
    With `checkpoint_dir`, each finished scenario is saved there and reused on a rerun (a scenario takes
    10-20 min on the largest site, so a crash must not lose the others); a file is reused only if its key
    (config, cell, cap speed, scale, fraction) matches.
    """
    dt, rc = cfg.resample.dt, cfg.reliability
    top = cells[cells["rank"] == 1]
    if top.empty:
        raise ValueError(f"{site}: no ranked hotspot cell")
    c = top.iloc[0]
    cell = (float(c["x_min"]), float(c["x_min"]) + cell_m, float(c["y_min"]), float(c["y_min"]) + cell_m)
    zone = (cell[0] - ZONE_PAD_M, cell[1] + ZONE_PAD_M, cell[2] - ZONE_PAD_M, cell[3] + ZONE_PAD_M)
    in_cell = tracks["x"].between(cell[0], cell[1]) & tracks["y"].between(cell[2], cell[3])
    p85 = float(np.percentile(tracks.loc[in_cell, "speed_ms"], 85))
    sub = tracks[tracks["track_id"].isin(_near(tracks, zone, SUBSET_RADIUS_M))].reset_index(drop=True)
    sub.attrs = tracks.attrs
    t0 = float(tracks["t"].min())
    n_blocks = max(1, int(np.ceil((float(tracks["t"].max()) - t0) / rc.block_s)))
    full_in_cell = len(_in(_sm_tw(events), cell))

    scenarios = []
    ck = Path(checkpoint_dir) if checkpoint_dir else None
    if ck:
        ck.mkdir(parents=True, exist_ok=True)
    for scale in FOOTPRINT_SCALES:
        c2 = cfg.with_overrides({"pairs": {"all_pairs": False}, "metrics": {"footprint_scale": scale}})
        base = b_cell = b_zone = None  # computed on the first scenario of this scale that is not checkpointed
        for frac in CAP_FRACTIONS:
            cap_ms = frac * p85
            key = [config_hash(cfg), site, list(cell), round(cap_ms, 9), scale, frac, t0, n_blocks]
            f = ck / f"cf_{scale:.1f}_{frac:.1f}.json" if ck else None
            if f is not None and f.exists():
                saved = json.loads(f.read_text(encoding="utf-8"))
                if saved["key"] == key:
                    scenarios.append(saved["scenario"])
                    log.info("%s scale %.1f cap %.0f%%: reused checkpoint", site, scale, 100 * frac)
                    continue
            if base is None:
                base = _sm_tw(detect_conflicts(sub, c2))
                b_cell, b_zone = _in(base, cell), _in(base, zone)
            capped = cap_speeds(sub, zone, cap_ms, dt)
            cf = _sm_tw(detect_conflicts(capped, c2))
            a_cell, a_zone = _in(cf, cell), _in(cf, zone)
            slowed = sub.groupby("track_id")["t"].max() != capped.groupby("track_id")["t"].max()
            bc, ac = (_block_counts(e, t0, rc.block_s, n_blocks) for e in (b_cell, a_cell))
            bz, az = (_block_counts(e, t0, rc.block_s, n_blocks) for e in (b_zone, a_zone))
            scenario = {
                "footprint_scale": scale,
                "cap_fraction": frac,
                "cap_kmh": cap_ms * 3.6,
                "n_tracks_slowed": int(slowed.sum()),
                "observed_in_cell": len(b_cell),
                "counterfactual_in_cell": len(a_cell),
                "change_in_cell": len(a_cell) - len(b_cell),
                "change_in_cell_ci95": _boot_ci(bc, ac, rc.n_boot, rc.seed),
                "pct_change_in_cell": 100 * (len(a_cell) - len(b_cell)) / len(b_cell) if len(b_cell) else None,
                "observed_in_zone": len(b_zone),
                "counterfactual_in_zone": len(a_zone),
                "change_in_zone": len(a_zone) - len(b_zone),
                "change_in_zone_ci95": _boot_ci(bz, az, rc.n_boot, rc.seed),
                "observed_subset": len(base),
                "counterfactual_subset": len(cf),
            }
            scenarios.append(scenario)
            if f is not None:
                f.write_text(json.dumps({"key": key, "scenario": scenario}), encoding="utf-8")
            log.info("%s scale %.1f cap %.0f%%: cell %d -> %d", site, scale, 100 * frac, len(b_cell), len(a_cell))

    # the subset's baseline count in the cell at scale 1.0 is the same in every scenario of that scale
    subset_in_cell = next(s["observed_in_cell"] for s in scenarios if s["footprint_scale"] == 1.0)
    prim = next(s for s in scenarios if (s["cap_fraction"], s["footprint_scale"]) == PRIMARY)
    return {
        "schema_version": X.SCHEMA_VERSION,
        "site": site,
        "label": LABEL,
        "zone": {"x_min": zone[0], "x_max": zone[1], "y_min": zone[2], "y_max": zone[3]},
        "cap_kmh": prim["cap_kmh"],
        "n_tracks_slowed": prim["n_tracks_slowed"],
        "serious_moderate_tw": {
            "observed_all": prim["observed_subset"],
            "counterfactual_all": prim["counterfactual_subset"],
            "change_all": prim["counterfactual_subset"] - prim["observed_subset"],
            "observed_in_zone": prim["observed_in_zone"],
            "counterfactual_in_zone": prim["counterfactual_in_zone"],
            "change_in_zone": prim["change_in_zone"],
        },
        "assumptions": "Paths unchanged; only speeds above the cap inside the zone are reduced; later positions are "
        "delayed by the time lost; other road users do not react; volumes unchanged. Not validated. '_all' counts "
        f"cover the tracks within {SUBSET_RADIUS_M:g} m of the zone, not the whole site.",
        "top_hotspot": {
            "ix": int(c["ix"]),
            "iy": int(c["iy"]),
            "x_min": cell[0],
            "x_max": cell[1],
            "y_min": cell[2],
            "y_max": cell[3],
        },
        "cap_definition": CAP_DEFINITION,
        "speed_p85_kmh": p85 * 3.6,
        "n_speed_samples": int(in_cell.sum()),
        "zone_pad_m": ZONE_PAD_M,
        "subset_radius_m": SUBSET_RADIUS_M,
        "n_tracks_simulated": int(sub["track_id"].nunique()),
        "subset_check": {
            "full_run_in_cell": full_in_cell,
            "subset_in_cell": subset_in_cell,
            "match": full_in_cell == subset_in_cell,
        },
        "ci_method": f"paired block bootstrap: {rc.block_s:g} s blocks by event start, {rc.n_boot} resamples, "
        f"seed {rc.seed}; the same blocks are drawn for observed and counterfactual",
        "scenarios": scenarios,
        "statement": statement(scenarios),
    }


def statement(scenarios: list[dict]) -> str:
    """Plain-language verdict: is the in-cell change consistent in sign and does its CI exclude zero?"""
    parts = []
    for frac in CAP_FRACTIONS:
        rows = [s for s in scenarios if s["cap_fraction"] == frac]
        excl = [s for s in rows if s["change_in_cell_ci95"][1] < 0 or s["change_in_cell_ci95"][0] > 0]
        signs = {np.sign(s["change_in_cell"]) for s in rows}
        pcts = [s["pct_change_in_cell"] for s in rows if s["pct_change_in_cell"] is not None]
        rng = f"{min(pcts):+.0f}% to {max(pcts):+.0f}%" if pcts else "n/a"
        verdict = (
            "consistent in sign, CI excludes zero at every footprint scale"
            if len(excl) == len(rows) and len(signs) == 1
            else f"CI excludes zero at {len(excl)} of {len(rows)} footprint scales"
            + ("" if len(signs) == 1 else "; the sign changes with footprint scale (unstable)")
        )
        parts.append(f"cap {frac:.0%} of p85: change in top cell {rng} ({verdict})")
    return f"{LABEL}. " + "; ".join(parts) + "."


def main(argv: list[str] | None = None) -> None:
    from nearmiss.io import load_tracks
    from nearmiss.pipeline import ROOT, find_csv

    ap = argparse.ArgumentParser(description="Speed-cap counterfactual (" + LABEL + ").")
    ap.add_argument("--site", required=True)
    ap.add_argument("--cap-kmh", type=float, required=True)
    ap.add_argument("--zone", type=float, nargs=4, metavar=("X_MIN", "X_MAX", "Y_MIN", "Y_MAX"), required=True)
    ap.add_argument("--data-root", type=Path, default=ROOT / "data" / "raw")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    tracks = load_tracks(find_csv(args.site, args.data_root), cfg, args.site)
    res = counterfactual(tracks, cfg, tuple(args.zone), args.cap_kmh, args.site)
    X.validate("counterfactual", X.clean(res))
    X.write_json(args.out / args.site / "counterfactual.json", res)
    print(json.dumps(X.clean(res), indent=1))


if __name__ == "__main__":
    main()
