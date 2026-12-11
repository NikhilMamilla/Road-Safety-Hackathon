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
