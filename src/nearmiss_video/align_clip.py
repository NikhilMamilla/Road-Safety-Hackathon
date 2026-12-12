"""Align a sample clip to its trajectory CSVs (time offset + pixel->metre similarity).

    python -m nearmiss_video.align_clip --clip Del4

Needs the bootstrap output (python -m nearmiss_video.bootstrap) and the tidy ground-truth tables
cached by python -m nearmiss_video.groundtruth. Writes <work>/<clip>/align_<site>.json.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from nearmiss_video import align as AL
from nearmiss_video.clips import CLIPS

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "data" / "raw" / "video_work"
# a coarse peak whose runner-up (> 5 s away) reaches this share of it is not a unique answer
AMBIGUOUS_RATIO = 0.85


def points_by_frame(blobs: np.ndarray, sel: np.ndarray | None = None) -> list[tuple[float, np.ndarray]]:
    b = blobs if sel is None else blobs[sel]
    out = []
    for f in np.unique(b[:, 0]):
        r = b[b[:, 0] == f]
        out.append((float(r[0, 1]), r[:, 2:4]))
    return out


def align_site(
    blobs: np.ndarray,
    gt: pd.DataFrame,
    body: np.ndarray | None = None,
    grid=None,
    coarse: AL.CoarseHit | None = None,
    log=print,
) -> dict:
    """Coarse x-t search on moving blobs, then similarity/time/rate refinement.

    `body`: shadow-free blobs. When given, the final geometric fit uses them, because blobs that
    include a cast shadow have centres shifted towards the shadow (about 1 m on Del4).
    """
    t0 = time.perf_counter()
    dirs = AL.blob_direction(blobs)
    if coarse is None:
        grid = np.arange(7.0, 14.01, 0.5) if grid is None else grid
        best = AL.xt_search(blobs, dirs, gt, grid)[0]
        log(f"  coarse: {best.as_dict()}  ({time.perf_counter() - t0:.0f} s)")
        # fine scale around the best
        fine = AL.xt_search(blobs, dirs, gt, np.arange(best.px_per_m - 0.3, best.px_per_m + 0.31, 0.05))
        fine = [h for h in fine if h.flip_x == best.flip_x and h.direction == best.direction]
        best = fine[0] if fine and fine[0].score >= best.score else best
    else:
        best = coarse
    log(f"  coarse/fine: {best.as_dict()}")

    # only traffic moving the way this file's traffic moves (each file is one direction)
    same_dir = np.isfinite(dirs) & (np.sign(dirs) == best.direction) & (np.abs(dirs) > 0.5)
    pbf = points_by_frame(blobs, same_dir)
    gti = AL.GtIndex(gt)
    cands = []
    for reflect in (False, True):
        init, peak = AL.initial_similarity(best, pbf, gti, reflect)
        sim, src, dst = AL.refine_similarity(pbf, gti, init, best.t_offset)
        med, n, nf = AL.residual(pbf, gti, sim, best.t_offset, 1.0, 1.5)
        cands.append((n, -med, reflect, sim))
        log(f"  reflect={reflect}: y-peak {peak:.3f} median {med:.3f} m on {n} pairs within 1.5 m")
    cands.sort(key=lambda c: (c[0], c[1]), reverse=True)  # most matched pairs wins
    _, _, reflect, sim = cands[0]
    sim, t_off, shadow_med = AL.refine_joint(pbf, gti, sim, best.t_offset, gates_m=(3.0, 2.0, 1.5))
    log(f"  joint (shadowed blobs): t_offset {t_off:.2f} median {shadow_med:.3f} m")
    if body is not None and len(body):
        bdirs = AL.blob_direction(body)
        bsel = np.isfinite(bdirs) & (np.sign(bdirs) == best.direction) & (np.abs(bdirs) > 0.5)
        pbf = points_by_frame(body, bsel)
    res = finish(pbf, gti, sim, t_off, log)
    res["fit_points"] = "shadow-free body blobs, same direction" if body is not None and len(body) else "moving blobs"
    res["median_m_with_shadow_blobs"] = shadow_med
    res["coarse"] = best.as_dict()
    res["coarse_runner_up_ratio"] = best.second / best.score if best.score > 0 else None
    res["runtime_s"] = round(time.perf_counter() - t0, 1)
    return res


def finish(pbf, gti: AL.GtIndex, sim: AL.Similarity, t_off: float, log=print) -> dict:
    """Playback rate, then joint time + similarity on the given points; residual statistics."""
    sim, t_off, _ = AL.refine_joint(pbf, gti, sim, t_off, span_s=0.3, gates_m=(2.5, 2.0, 1.5, 1.0))
    mid = float(np.median([t for t, _ in pbf]))
    rate_best = (1.0, np.inf)
    for rate in np.arange(0.98, 1.02001, 0.0025):
        off = t_off + (1.0 - rate) * mid  # keep the clip centre fixed while changing the rate
        med, n, _ = AL.residual(pbf, gti, sim, off, float(rate), 1.0)
        if n >= 50 and med < rate_best[1]:
            rate_best = (float(rate), med)
    rate = rate_best[0]
    t_off = t_off + (1.0 - rate) * mid
    sim, t_off, _ = AL.refine_joint(pbf, gti, sim, t_off, rate, span_s=0.1, steps_s=(0.01,), gates_m=(1.5, 1.0))
    sim, src, dst = AL.refine_similarity(pbf, gti, sim, t_off, rate, gates_m=(1.0,))
    r = np.hypot(*(sim.to_m(src) - dst).T)
    out = AL.Alignment(sim, t_off, rate, float(np.sqrt(np.mean(r**2))), float(np.median(r)), len(r), len(pbf))
    res = out.as_dict()
    res["residual_p90_m"] = float(np.percentile(r, 90))
    res["residual_gate_m"] = 1.0
    log(
        f"  final: t_offset {t_off:.3f} rate {rate:.4f} median {np.median(r):.3f} m rmse {res['rmse_m']:.3f} n {len(r)}"
    )
    return res


def combined_gt(gts: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Direction files that share one coordinate frame, as one table (track ids made unique)."""
    parts, off = [], 0
    for site in sorted(gts):
        g = gts[site].copy()
        g["track_id"] = g["track_id"] + off
        g["site"] = site
        off = int(g["track_id"].max()) + 1
        parts.append(g)
    return pd.concat(parts, ignore_index=True)


def align_combined(body: np.ndarray, gts: dict[str, pd.DataFrame], per_site: dict[str, dict], log=print) -> dict:
    """Final fit for a clip whose two direction files share a frame: both directions at once.

    Opposite traffic separates a time error from an along-road shift, which one direction cannot.
    """
    t0 = time.perf_counter()
    start = max(per_site.values(), key=lambda r: r["n_pairs"])
    al = AL.Alignment.from_dict(start)
    gti = AL.GtIndex(combined_gt(gts))
    pbf = points_by_frame(body)
    res = finish(pbf, gti, al.sim, al.t_offset, log)
    res["fit_points"] = "shadow-free body blobs, both directions"
    res["sites"] = sorted(gts)
    res["runtime_s"] = round(time.perf_counter() - t0, 1)
    return res


def consistency(a: dict, b: dict, width: int = 1920, height: int = 1080) -> dict:
    """How far two independent alignments disagree: frame corners (m) and time offset (s)."""
    sa, sb = AL.Alignment.from_dict(a).sim, AL.Alignment.from_dict(b).sim
    c = np.array([[0, 0], [width, 0], [0, height], [width, height], [width / 2, height / 2]], float)
    d = np.hypot(*(sa.to_m(c) - sb.to_m(c)).T)
    return {
        "corner_disagreement_m_max": float(d.max()),
        "centre_disagreement_m": float(d[-1]),
        "t_offset_diff_s": float(a["t_offset_s"] - b["t_offset_s"]),
        "scale_ratio": float(sa.scale / sb.scale),
        "rotation_diff_deg": float(np.degrees(sa.theta - sb.theta)),
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clip", choices=list(CLIPS), nargs="+", default=list(CLIPS))
    ap.add_argument("--site", nargs="*", default=None, help="only these ground-truth sites")
    ap.add_argument("--reuse-coarse", action="store_true", help="skip the slow x-t search if a previous result exists")
    args = ap.parse_args(argv)
    for c in args.clip:
        clip = CLIPS[c]
        npz = np.load(WORK / c / "bootstrap.npz")
        blobs, body = npz["blobs"], npz["body"] if "body" in npz else None
        gts: dict[str, pd.DataFrame] = {}
        per_site: dict[str, dict] = {}
        for site in clip.gt_sites:
            if args.site and site not in args.site:
                continue
            print(f"{c} -> {site}", flush=True)
            gts[site] = pd.read_parquet(WORK / "gt" / f"{site}.parquet")
            prev = WORK / c / f"align_{site}.json"
            coarse = None
            if args.reuse_coarse and prev.exists():
                coarse = AL.CoarseHit(**json.loads(prev.read_text(encoding="utf-8"))["coarse"])
            res = align_site(blobs, gts[site], body, coarse=coarse, log=lambda m: print(m, flush=True))
            res.update(clip=c, site=site)
            prev.write_text(json.dumps(res, indent=1), encoding="utf-8")
            per_site[site] = res
        if len(per_site) == 2:
            a, b = (per_site[s] for s in clip.gt_sites)
            if clip.shared_frame:
                cons = consistency(a, b)
                print(f"  consistency {clip.gt_sites}: {json.dumps(cons)}", flush=True)
                anchor = min(per_site, key=lambda s: per_site[s]["coarse_runner_up_ratio"])
                ambiguous = [s for s, r in per_site.items() if r["coarse_runner_up_ratio"] > AMBIGUOUS_RATIO]
                print(f"  anchor {anchor}; ambiguous coarse peaks: {ambiguous}", flush=True)
                start = {anchor: per_site[anchor]}  # the combined fit starts from the clear one
                comb = align_combined(body, gts, start, log=lambda m: print(m, flush=True))
                comb.update(
                    clip=c,
                    anchor_site=anchor,
                    ambiguous_sites=ambiguous,
                    coarse_runner_up_ratio={s: r["coarse_runner_up_ratio"] for s, r in per_site.items()},
                    consistency_between_independent_fits=cons if not ambiguous else None,
                    note="both direction files share one frame and clock; the fit uses both directions at once",
                )
                (WORK / c / "align_combined.json").write_text(json.dumps(comb, indent=1), encoding="utf-8")
            else:
                print(f"  t_offset difference {a['t_offset_s'] - b['t_offset_s']:.3f} s", flush=True)


if __name__ == "__main__":
    main()
