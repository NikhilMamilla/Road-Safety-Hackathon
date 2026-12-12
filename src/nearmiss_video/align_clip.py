"""Align a sample clip to its trajectory CSVs (time offset + pixel->metre similarity).

    python -m nearmiss_video.align_clip --clip Del4

Needs the bootstrap output (python -m nearmiss_video.bootstrap) and the tidy ground-truth tables
cached by python -m nearmiss_video.groundtruth. Writes <work>/<clip>/align_<site>.json.
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from nearmiss_video import align as AL
from nearmiss_video.clips import CLIPS

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "data" / "raw" / "video_work"
# a coarse peak whose runner-up (> 5 s away) reaches this share of it is not a unique answer
AMBIGUOUS_RATIO = 0.85
# votes per evaluation in the translation search (about 0.05 s each)
VOTE_PAIRS = 300_000
KEEP_FROM_PLAIN = ("fit_points", "coarse", "coarse_runner_up_ratio", "vote", "vote_runner_up_ratio", "imposed_px_per_m")


def points_by_frame(blobs: np.ndarray, sel: np.ndarray | None = None) -> list[tuple[float, np.ndarray]]:
    b = blobs if sel is None else blobs[sel]
    out = []
    for f in np.unique(b[:, 0]):
        r = b[b[:, 0] == f]
        out.append((float(r[0, 1]), r[:, 2:4]))
    return out


@dataclass
class VoteStage:
    coarse: AL.CoarseHit
    hits: list  # AL.VoteHit, best first
    pbf: list  # points by frame used for the fit (same direction)
    gti: AL.GtIndex
    t_start: float

    def best_at_scale(self, px_per_m: float | None) -> AL.VoteHit:
        if px_per_m is None:
            return self.hits[0]
        near = [h for h in self.hits if abs(h.sim.px_per_m - px_per_m) < 0.11]
        return near[0] if near else self.hits[0]

    def runner_up_ratio(self, hit: AL.VoteHit, exclusion_s: float = 1.0) -> float | None:
        """Best share more than `exclusion_s` from `hit` in time, relative to `hit`'s share."""
        far = [h.share for h in self.hits if abs(h.t_offset - hit.t_offset) > exclusion_s]
        return max(far) / hit.share if far and hit.share > 0 else None


def vote_stage(
    blobs: np.ndarray,
    gt: pd.DataFrame,
    body: np.ndarray | None = None,
    grid=None,
    coarse: AL.CoarseHit | None = None,
    log=print,
) -> VoteStage:
    """Coarse x-t search on moving blobs, then translation voting over time, scale and reflection.

    `body`: shadow-free blobs. When given, voting and the fit use them, because blobs that include a
    cast shadow have centres shifted towards the shadow (about 1 m on Del4).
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
    pts = body if body is not None and len(body) else blobs
    pdirs = AL.blob_direction(pts) if pts is not blobs else dirs
    # only traffic moving the way this file's traffic moves (each file is one direction)
    sel = np.isfinite(pdirs) & (np.sign(pdirs) == best.direction) & (np.abs(pdirs) > 0.5)
    pbf = points_by_frame(pts, sel)
    gti = AL.GtIndex(gt)
    theta = 0.0 if best.flip_x > 0 else np.pi
    # the x-t peak fixes time and scale only roughly: in steady traffic a time error trades against an
    # along-road shift and a scale change, so the vote searches +-6 s and +-20 % around it
    # every frame contributes (video points x reference positions) votes; dense traffic (DEL2, about
    # 150 vehicles in view) needs a sparser frame sample to keep each evaluation near VOTE_PAIRS
    n_px = float(np.mean([len(p) for _, p in pbf]))
    n_gt = float(np.mean([len(gti.at(best.t_offset + t)[1]) for t, _ in pbf[::10]]))
    step = max(3, int(np.ceil(len(pbf) * n_px * n_gt / VOTE_PAIRS)))
    hits = AL.vote_search(pbf[::step], gti, best.t_offset, best.px_per_m, theta, scale_span=0.2)
    h = hits[0]
    log(f"  vote: share {h.share:.3f} at t_offset {h.t_offset:.2f}, {h.sim.px_per_m:.2f} px/m, reflect {h.sim.reflect}")
    return VoteStage(best, hits, pbf, gti, t0)


def refine_stage(vs: VoteStage, px_per_m: float | None = None, log=print) -> dict:
    """Similarity and time refinement from the best vote (at a given scale, when one is imposed)."""
    h = vs.best_at_scale(px_per_m)
    sim, _, _ = AL.refine_similarity(vs.pbf, vs.gti, h.sim, h.t_offset, gates_m=(2.0, 1.5, 1.0))
    res = finish(vs.pbf, vs.gti, sim, h.t_offset, log)
    res["fit_points"] = "shadow-free body blobs, same direction"
    res["coarse"] = vs.coarse.as_dict()
    res["coarse_runner_up_ratio"] = vs.coarse.second / vs.coarse.score if vs.coarse.score > 0 else None
    res["vote"] = {"share": h.share, "t_offset_s": h.t_offset, "px_per_m": h.sim.px_per_m, "reflect": h.sim.reflect}
    res["vote_runner_up_ratio"] = vs.runner_up_ratio(h)
    res["imposed_px_per_m"] = px_per_m
    res["runtime_s"] = round(time.perf_counter() - vs.t_start, 1)
    return res


def align_site(blobs, gt, body=None, grid=None, coarse=None, log=print) -> dict:
    """One direction file on its own: vote, then refine."""
    return refine_stage(vote_stage(blobs, gt, body, grid, coarse, log), None, log)


def shared_scale(stages: dict[str, VoteStage]) -> tuple[float, dict]:
    """The scale that maximises the summed best vote of all files of one image.

    Files that show the same image must share its scale. Opposite traffic directions trade time
    against scale in opposite ways, so the sum is sharper than either file alone (Del4: DEL4 alone
    has near-equal peaks at 9.8 and 11.0 px/m; with DEL5 the sum prefers 9.8).
    """
    prof: dict[str, dict[float, float]] = {}
    for s, vs in stages.items():
        p: dict[float, float] = {}
        for h in vs.hits:
            k = round(h.sim.px_per_m, 1)
            p[k] = max(p.get(k, 0.0), h.share)
        prof[s] = p
    common = sorted(set.intersection(*(set(p) for p in prof.values())))
    sums = {k: sum(prof[s][k] for s in stages) for k in common}
    k = max(sums, key=sums.get)
    return float(k), {"profile": {str(c): round(v, 4) for c, v in sums.items()}, "chosen_px_per_m": k}


def finish(pbf, gti: AL.GtIndex, sim: AL.Similarity, t_off: float, log=print) -> dict:
    """Playback rate, then joint time + similarity on the given points; residual statistics."""
    sim, t_off, _ = AL.refine_joint(pbf, gti, sim, t_off, span_s=0.3, gates_m=(2.5, 2.0, 1.5, 1.0))
    mid = float(np.median([t for t, _ in pbf]))
    rate_best = (1.0, np.inf)
    for rate in np.arange(0.98, 1.02001, 0.0025):
        off = t_off + (1.0 - rate) * mid  # keep the clip centre fixed while changing the rate
        cost = AL.truncated_cost(pbf, gti, sim, off, float(rate), 1.0)
        if cost < rate_best[1]:
            rate_best = (float(rate), cost)
    rate = rate_best[0]
    t_off = t_off + (1.0 - rate) * mid
    sim, t_off, _ = AL.refine_joint(pbf, gti, sim, t_off, rate, span_s=0.1, steps_s=(0.01,), gates_m=(1.5, 1.0))
    sim, src, dst = AL.refine_similarity(pbf, gti, sim, t_off, rate, gates_m=(1.0,))
    r = np.hypot(*(sim.to_m(src) - dst).T)
    out = AL.Alignment(sim, t_off, rate, float(np.sqrt(np.mean(r**2))), float(np.median(r)), len(r), len(pbf))
    res = out.as_dict()
    res["residual_p90_m"] = float(np.percentile(r, 90))
    res["residual_gate_m"] = 1.0
    res["reference_coverage_1m"] = AL.reference_coverage(pbf, gti, sim, t_off, rate)
    log(
        f"  final: t_offset {t_off:.3f} rate {rate:.4f} median {np.median(r):.3f} m rmse {res['rmse_m']:.3f} "
        f"n {len(r)} coverage {res['reference_coverage_1m']:.3f}"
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


def align_combined(body: np.ndarray, gts: dict[str, pd.DataFrame], start: dict, log=print) -> dict:
    """Final fit for a clip whose two direction files share a frame: both directions at once.

    Opposite traffic separates a time error from an along-road shift, which one direction cannot.
    Starts from one file's fit (the anchor); the image terms (lens, tilt) are fitted on both
    directions together, so a file with an ambiguous fit of its own cannot bias them.
    """
    t0 = time.perf_counter()
    al = AL.Alignment.from_dict(start)
    gti = AL.GtIndex(combined_gt(gts))
    pbf = points_by_frame(body)
    sims, info = AL.fit_image_terms({"combined": (pbf, gti, al)})
    log(f"  image terms: k1 {info['k1']:.4f} p1 {info['p1']:.4f} p2 {info['p2']:.4f}")
    res = finish(pbf, gti, sims["combined"], al.t_offset, log)
    res["fit_points"] = "shadow-free body blobs, both directions"
    res["image_terms"] = info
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
        stages: dict[str, VoteStage] = {}
        log = lambda m: print(m, flush=True)  # noqa: E731
        for site in clip.gt_sites:
            if args.site and site not in args.site:
                continue
            print(f"{c} -> {site}", flush=True)
            gts[site] = pd.read_parquet(WORK / "gt" / f"{site}.parquet")
            prev = WORK / c / f"align_{site}.json"
            coarse = None
            if args.reuse_coarse and prev.exists():
                coarse = AL.CoarseHit(**json.loads(prev.read_text(encoding="utf-8"))["coarse"])
            stages[site] = vote_stage(blobs, gts[site], body, coarse=coarse, log=log)
        scale, scale_info = None, None
        if len(stages) == 2 and not clip.shared_frame:
            # separate metric frames, one image: impose the image's scale on both files
            scale, scale_info = shared_scale(stages)
            print(f"  shared scale {scale:.1f} px/m: {json.dumps(scale_info['profile'])}", flush=True)
        per_site: dict[str, dict] = {}
        for site, vs in stages.items():
            print(f"{c} -> {site}: refine (plain similarity)", flush=True)
            res = refine_stage(vs, scale, log=log)
            res.update(clip=c, site=site, shared_scale=scale_info)
            per_site[site] = res
        if clip.shared_frame and len(per_site) == 2:
            a, b = (per_site[s] for s in clip.gt_sites)
            for site, res in per_site.items():  # per-file plain fits, kept for the record and the check
                (WORK / c / f"align_{site}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
            cons = consistency(a, b)
            print(f"  consistency {clip.gt_sites}: {json.dumps(cons)}", flush=True)
            anchor = min(per_site, key=lambda s: per_site[s]["coarse_runner_up_ratio"])
            ambiguous = [s for s, r in per_site.items() if r["coarse_runner_up_ratio"] > AMBIGUOUS_RATIO]
            print(f"  anchor {anchor}; ambiguous coarse peaks: {ambiguous}", flush=True)
            comb = align_combined(body, gts, per_site[anchor], log=log)
            comb.update(
                clip=c,
                anchor_site=anchor,
                ambiguous_sites=ambiguous,
                coarse_runner_up_ratio={s: r["coarse_runner_up_ratio"] for s, r in per_site.items()},
                consistency_between_independent_fits=cons if not ambiguous else None,
                note="both direction files share one frame and clock; the fit uses both directions at once",
            )
            (WORK / c / "align_combined.json").write_text(json.dumps(comb, indent=1), encoding="utf-8")
            continue
        # separate frames (or one file): image terms shared by the files, each keeps its similarity
        fits = {s: (stages[s].pbf, stages[s].gti, AL.Alignment.from_dict(per_site[s])) for s in per_site}
        sims, info = AL.fit_image_terms(fits)
        print(f"  image terms: k1 {info['k1']:.4f} p1 {info['p1']:.4f} p2 {info['p2']:.4f}", flush=True)
        for site in per_site:
            pbf, gti, al = fits[site]
            print(f"{c} -> {site}: refine with image terms", flush=True)
            res = finish(pbf, gti, sims[site], al.t_offset, log)
            res.update({k: per_site[site][k] for k in KEEP_FROM_PLAIN})
            plain = {k: per_site[site][k] for k in ("similarity", "t_offset_s", "median_m", "n_pairs")}
            plain["reference_coverage_1m"] = per_site[site]["reference_coverage_1m"]
            res.update(clip=c, site=site, shared_scale=scale_info, image_terms=info, plain_similarity_fit=plain)
            (WORK / c / f"align_{site}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
            per_site[site] = res
        if len(per_site) == 2:
            a, b = (per_site[s] for s in clip.gt_sites)
            sa, sb = (AL.Alignment.from_dict(r).sim for r in (a, b))
            check = {"t_offset_diff_s": a["t_offset_s"] - b["t_offset_s"], "scale_ratio": sa.scale / sb.scale}
            print(f"  separate frames, one image: {json.dumps(check)}", flush=True)
            (WORK / c / "align_check.json").write_text(json.dumps(check, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
