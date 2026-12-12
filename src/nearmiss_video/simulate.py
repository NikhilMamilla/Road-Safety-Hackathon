"""Full-length check: does the engine's output survive video-like trajectory errors?

    python -m nearmiss_video.simulate                  # all six sites, error rates measured per clip
    python -m nearmiss_video.simulate --sites DEL4 --seeds 1

The sample clips are 18 s long, far too short to compare hotspot rankings or site rates. This takes
each site's full published trajectories and injects the errors the video pipeline was *measured* to
make on that site's clip (results/video_eval/<clip>/metrics.json):

- position noise with the measured tracking RMSE, correlated in time (AR(1)); the correlation time is
  chosen per clip so that the simulated median speed error matches the measured one (position RMSE
  alone does not say how smooth the error is, and speeds and severity depend on that);
- whole tracks lost, at the measured mostly-lost share;
- fragmentation: each track is cut into extra ids at the measured rate (fragments per reference track,
  per second of track).

False tracks are not injected (the evaluation reports them separately). Both the clean and the
perturbed tables go through the same path as video tracks (dataset CSV, engine smoothing, class-default
footprints), so the only difference between them is the injected error. Writes
results/video_sim/summary.json. This is a simulation, not a measurement on video.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import lfilter
from scipy.stats import kendalltau

from nearmiss_video.evaluate import OUT as EVAL_OUT

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "video_sim"
SITE_CLIP = {"DEL2": "Del2", "DEL3": "Del2", "DEL4": "Del4", "DEL5": "Del4", "NDA_1": "NDA", "NDA_2": "NDA"}


@dataclass
class ErrorModel:
    sigma_m: float  # per-axis position noise
    lost_share: float  # share of tracks missed entirely
    split_per_s: float  # extra ids per second of track
    tau_s: float = 0.5  # noise correlation time (assumption)
    source: str = ""

    @classmethod
    def from_metrics(cls, clip: str, tau_s: float = 0.5, root: Path = EVAL_OUT) -> ErrorModel:
        m = json.loads((root / clip / "metrics.json").read_text(encoding="utf-8"))["tracking"]
        n = m["n_reference_tracks_seen_1s"]
        mean_s = m["reference_track_seconds"] / n
        return cls(
            sigma_m=m["position_rmse_m"] / np.sqrt(2),
            lost_share=m["mostly_lost_share"],
            split_per_s=max(m["fragments_per_reference_track"] - 1.0, 0.0) / mean_s,
            tau_s=tau_s,
            source=f"results/video_eval/{clip}/metrics.json",
        )


def perturb(raw: pd.DataFrame, em: ErrorModel, rng: np.random.Generator, dt: float = 0.1) -> pd.DataFrame:
    """raw: track_id, vtype, t, x, y on a regular grid. Returns the perturbed table with new ids."""
    phi = float(np.exp(-dt / em.tau_s))
    gain = np.sqrt(1 - phi**2)
    parts = []
    for tid, g in raw.sort_values(["track_id", "t"]).groupby("track_id", sort=False):
        if rng.random() < em.lost_share:
            continue
        g = g.copy()
        n = len(g)
        for col in ("x", "y"):  # stationary AR(1) with standard deviation sigma
            w = rng.normal(0.0, em.sigma_m, n)
            e0 = rng.normal(0.0, em.sigma_m)
            g[col] = g[col].to_numpy() + lfilter([gain], [1.0, -phi], w, zi=[phi * e0])[0]
        t = g["t"].to_numpy()
        k = rng.poisson(em.split_per_s * max(t[-1] - t[0], 0.0))
        cuts = np.sort(rng.uniform(t[0], t[-1], k)) if k else np.zeros(0)
        seg = np.searchsorted(cuts, t, side="right")
        g["track_id"] = int(tid) * 100 + seg
        parts.append(g)
    return pd.concat(parts, ignore_index=True) if parts else raw.iloc[:0].copy()


def through_video_path(raw: pd.DataFrame, site: str, tmp: Path) -> pd.DataFrame:
    from nearmiss_video.totable import load_video_tracks, to_dataset_csv  # noqa: PLC0415

    return load_video_tracks(to_dataset_csv(raw[["track_id", "vtype", "t", "x", "y"]], tmp / f"{site}.csv"), site)


def engine_summary(tracks: pd.DataFrame, cfg, grid=None) -> dict:
    from nearmiss.exposure import exposure  # noqa: PLC0415
    from nearmiss.hotspots import hotspot_cells  # noqa: PLC0415
    from nearmiss_video.engine import detect  # noqa: PLC0415

    close_m, dt = cfg.metrics.lateral.close_pass_lateral_m, cfg.resample.dt
    ev = detect(tracks, cfg)
    exp = exposure(tracks, ev, close_m, dt)
    cells, grid = hotspot_cells(ev, tracks, cfg.hotspots, close_m, dt, grid=grid)
    return {"events": ev, "exposure": exp, "cells": cells, "grid": grid}


def compare(clean: dict, noisy: dict) -> dict:
    sa = clean["cells"].loc[clean["cells"]["score"] > 0, "score"]
    sb = noisy["cells"].loc[noisy["cells"]["score"] > 0, "score"]
    union = sa.index.union(sb.index)
    va, vb = sa.reindex(union, fill_value=0), sb.reindex(union, fill_value=0)

    def top(s, k):
        return set(s.sort_values(ascending=False, kind="stable").index[:k])

    ea, eb = clean["exposure"], noisy["exposure"]
    k10 = min(10, len(sa))
    tau = kendalltau(va, vb).statistic if len(union) >= 3 else float("nan")
    rate = "serious_moderate_per_1000_two_wheelers"
    return {
        "two_wheelers": [ea["n_two_wheelers"], eb["n_two_wheelers"]],
        "events_two_wheeler": [ea["n_events"], eb["n_events"]],
        "rate_per_1000_two_wheelers": [ea[rate], eb[rate]],
        "events_per_hour": [ea["events_per_hour"], eb["events_per_hour"]],
        "top3_overlap": len(top(va, 3) & top(vb, 3)) / 3 if len(sa) >= 3 else None,
        "top10_overlap": len(top(va, k10) & top(vb, k10)) / k10 if k10 else None,
        "kendall_tau_cells": None if np.isnan(tau) else float(tau),
    }


def speed_check(clean_t: pd.DataFrame, noisy_t: pd.DataFrame) -> float:
    """Median |speed error| of perturbed vs clean tracks on common grid times (first fragment of each id)."""
    c = clean_t.set_index(["track_id", "t"])["speed_ms"]
    n = noisy_t.assign(track_id=noisy_t["track_id"] // 100)
    n = n.drop_duplicates(["track_id", "t"]).set_index(["track_id", "t"])["speed_ms"]
    j = c.to_frame("c").join(n.to_frame("n"), how="inner")
    return float(np.median(np.abs(j["c"] - j["n"]))) if len(j) else float("nan")


TAU_GRID = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0)


def calibrate_tau(raw: pd.DataFrame, em: ErrorModel, target_ms: float, tmp: Path, n_tracks: int = 400) -> float:
    """Noise correlation time whose simulated median |speed error| is closest to the measured one.

    Position noise alone (no lost tracks, no cuts), on a subset of moving tracks, for each value of TAU_GRID.
    """
    ids = raw.groupby("track_id")["x"].agg(lambda s: s.max() - s.min())
    pick = ids[ids > 20].index[:n_tracks]
    sub = raw[raw["track_id"].isin(pick)]
    clean = through_video_path(sub, "tau_clean", tmp)
    best, err = em.tau_s, float("inf")
    for tau in TAU_GRID:
        noise = ErrorModel(em.sigma_m, 0.0, 0.0, tau)
        sim = speed_check(clean, through_video_path(perturb(sub, noise, np.random.default_rng(7)), "tau", tmp))
        if abs(sim - target_ms) < err:
            best, err = tau, abs(sim - target_ms)
    return best


ABLATIONS = {
    "noise_only": dict(lost_share=0.0, split_per_s=0.0),
    "fragmentation_only": dict(sigma_m=0.0, lost_share=0.0),
    "lost_only": dict(sigma_m=0.0, split_per_s=0.0),
}


def simulate(sites, seeds: int = 3, tau_s: float | None = None, out: Path = OUT, ablate=()) -> dict:
    """tau_s None: calibrate the noise correlation time per clip on the measured speed error."""
    from nearmiss.config import load_config  # noqa: PLC0415
    from nearmiss_video.groundtruth import load  # noqa: PLC0415

    cfg = load_config()
    res = {"note": "simulation: published trajectories with injected, measured video errors", "sites": {}}
    taus: dict[str, float] = {}
    with tempfile.TemporaryDirectory(dir=out.parent if out.parent.exists() else None) as td:
        tmp = Path(td)
        for site in sites:
            clip = SITE_CLIP[site]
            measured = json.loads((EVAL_OUT / clip / "metrics.json").read_text(encoding="utf-8"))["speed_error"]
            raw = load(site)[["track_id", "vtype", "t", "x", "y"]]
            em = ErrorModel.from_metrics(clip, tau_s or 0.5)
            if tau_s is None:
                if clip not in taus:  # once per clip: both files of a clip share its error model
                    taus[clip] = calibrate_tau(raw, em, measured["median_abs_ms"], tmp)
                em.tau_s = taus[clip]
            clean_t = through_video_path(raw, f"{site}_clean", tmp)
            clean = engine_summary(clean_t, cfg)

            def run(model: ErrorModel, seed: int, site=site, raw=raw, clean=clean, clean_t=clean_t) -> dict:
                rng = np.random.default_rng([seed, sum(map(ord, site))])
                noisy_t = through_video_path(perturb(raw, model, rng), f"{site}_noisy{seed}", tmp)
                r = compare(clean, engine_summary(noisy_t, cfg, grid=clean["grid"]))
                r["median_abs_speed_error_ms"] = speed_check(clean_t, noisy_t)
                return r

            runs = []
            for s in range(seeds):
                runs.append(run(em, s))
                print(json.dumps({"site": site, "seed": s, **runs[-1]}), flush=True)
            entry = {
                "clip": clip,
                "error_model": asdict(em),
                "tau_calibrated": tau_s is None,
                "measured_median_abs_speed_error_ms": measured["median_abs_ms"],
                "runs": runs,
            }
            if site in ablate:
                entry["ablation_seed0"] = {}
                for name, change in ABLATIONS.items():
                    entry["ablation_seed0"][name] = run(ErrorModel(**{**asdict(em), **change}), 0)
                    print(json.dumps({"site": site, "ablation": name, **entry["ablation_seed0"][name]}), flush=True)
            res["sites"][site] = entry
    res["ranking"] = rank_check(res["sites"]) if len(sites) > 1 else None
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return res


def rank_check(sites: dict) -> dict:
    """Site ranking on the headline rate: clean vs each perturbed run."""
    names = sorted(sites)
    clean = [sites[s]["runs"][0]["rate_per_1000_two_wheelers"][0] for s in names]
    n_runs = min(len(sites[s]["runs"]) for s in names)
    per = []
    for i in range(n_runs):
        noisy = [sites[s]["runs"][i]["rate_per_1000_two_wheelers"][1] for s in names]
        per.append(
            {
                "kendall_tau_sites": float(kendalltau(clean, noisy).statistic),
                "same_top_site": int(np.argmax(clean)) == int(np.argmax(noisy)),
                "noisy_order": [names[j] for j in np.argsort(noisy)[::-1]],
            }
        )
    return {"clean_order": [names[j] for j in np.argsort(clean)[::-1]], "runs": per}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sites", nargs="+", default=list(SITE_CLIP))
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument(
        "--tau-s", type=float, default=None, help="noise correlation time (default: calibrated per clip on speed error)"
    )
    ap.add_argument("--ablate", nargs="*", default=["DEL2", "DEL4", "NDA_1"], help="sites to run one-error-at-a-time")
    args = ap.parse_args(argv)
    simulate(args.sites, args.seeds, args.tau_s, ablate=set(args.ablate))


if __name__ == "__main__":
    main()
