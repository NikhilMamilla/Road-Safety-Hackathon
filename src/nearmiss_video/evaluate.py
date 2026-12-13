"""Evaluate video-derived trajectories against the published ones, on a held-out clip.

    python -m nearmiss_video.evaluate                                  # all clips, each by the model trained without it
    python -m nearmiss_video.evaluate --clip Del4 --threshold 0.3      # one clip, fixed score threshold
    python -m nearmiss_video.evaluate --clip Del4 --device cpu --max-frames 60 --threshold 0.3

Score threshold: by default each clip's operating threshold is the one with the best two-wheeler F1
on the other clips, so no clip's threshold is tuned on that clip.

Everything is scored inside the region the reference files cover (their carriageways): vehicles on
service roads exist in the video but in no CSV. Writes results/video_eval/<clip>/ (metrics.json,
reference and video track CSVs, engine JSON for both, failure-case frames).
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from scipy.stats import kendalltau

from nearmiss_video.align import Alignment, GtIndex, Similarity
from nearmiss_video.clips import CLIPS
from nearmiss_video.labels import CLASSES, WORK, clip_alignments
from nearmiss_video.stabilize import apply_affine

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "video_eval"
TWO = {"two_wheeler", "bicycle"}

# centre-distance gate for a detection to count as a reference vehicle: half the class-default width
# plus 0.5 m (the reference's own placement is not exact either)
MATCH_GATE_M = {
    "two_wheeler": 1.0,
    "bicycle": 1.0,
    "pedestrian": 0.9,
    "three_wheeler": 1.0,
    "car": 1.5,
    "medium": 1.8,
    "heavy": 2.2,
    "bus": 2.5,
}


# ----------------------------------------------------------------------------------- geometry


@dataclass
class ClipGeometry:
    """Maps every direction file into one metric frame: the first file's ("clip metres")."""

    clip: str
    sites: list[str]
    als: dict[str, Alignment]

    @classmethod
    def load(cls, clip: str, work: Path = WORK) -> ClipGeometry:
        sa = clip_alignments(clip, work)
        return cls(clip, [s.site for s in sa], {s.site: s.alignment for s in sa})

    @property
    def primary(self) -> Alignment:
        return self.als[self.sites[0]]

    @property
    def sim(self) -> Similarity:
        return self.primary.sim

    def site_to_clip(self, site: str, xy: np.ndarray) -> np.ndarray:
        if site == self.sites[0]:
            return np.asarray(xy, float).reshape(-1, 2)
        return self.sim.to_m(self.als[site].sim.to_px(xy))

    def video_to_primary_time(self, t_video):
        return self.primary.csv_time(t_video)


def gt_frame(geo: ClipGeometry, gtis: dict[str, GtIndex], t_video: float):
    """Reference vehicles visible at a video time: keys, clip-metre xy, vtypes, speeds."""
    ks, xs, vs, sp = [], [], [], []
    for j, s in enumerate(geo.sites):
        ids, xy, vt, speed = gtis[s].at(float(geo.als[s].csv_time(t_video)))
        if len(xy):
            ks.append(j * 10_000_000 + ids.astype(np.int64))
            xs.append(geo.site_to_clip(s, xy))
            vs.append(vt)
            sp.append(speed)
    if not ks:
        return np.zeros(0, np.int64), np.zeros((0, 2)), np.zeros(0, object), np.zeros(0)
    return np.concatenate(ks), np.vstack(xs), np.concatenate(vs), np.concatenate(sp)


def match(gt_xy, gt_vt, pr_xy) -> list[tuple[int, int, float]]:
    """Hungarian matching on centre distance with the reference vehicle's class gate."""
    if len(gt_xy) == 0 or len(pr_xy) == 0:
        return []
    d = np.linalg.norm(gt_xy[:, None] - pr_xy[None], axis=2)
    gate = np.array([MATCH_GATE_M[v] for v in gt_vt])[:, None]
    c = np.where(d <= gate, d, 1e6)
    r, k = linear_sum_assignment(c)
    return [(i, j, float(d[i, j])) for i, j in zip(r, k, strict=True) if c[i, j] < 1e6]


# ----------------------------------------------------------------------------------- detection


WARMUP = 5


def detect_clip(
    clip: str,
    weights: Path,
    device: str,
    max_frames: int | None,
    threshold: float = 0.15,
    work=WORK,
    fast: bool = False,
):
    """Run the detector on every new frame (with `fast`, frames at least FAST_MIN_GAP_S apart, as run.py
    --fast does); returns per-frame rows (x_ref_px, y_ref_px, class, score) and timing."""
    import cv2  # noqa: PLC0415
    import torch  # noqa: PLC0415

    from nearmiss_video.detector import Detector  # noqa: PLC0415
    from nearmiss_video.run import FAST_MIN_GAP_S, is_repeat, small_gray  # noqa: PLC0415
    from nearmiss_video.video import overlay_mask  # noqa: PLC0415

    d = work / clip
    z = np.load(d / "labels.npz")
    frames = sorted((d / "frames").glob("*.jpg"))[:max_frames]
    det = Detector(str(weights), device=device, threshold=threshold)
    if det.device.type == "cuda":
        torch.cuda.reset_peak_memory_stats()
    over = overlay_mask((1080, 1920), CLIPS[clip].overlays)
    out, idx, t_infer, t_decode, prev, n_rep, t_last = [], [], 0.0, 0.0, None, 0, -1e9
    for i, f in enumerate(frames):
        t0 = time.perf_counter()
        img = cv2.imread(str(f))
        t1 = time.perf_counter()
        sm = small_gray(img)
        rep, prev = is_repeat(prev, sm), sm
        if rep:  # a repeated picture under a new timestamp: stale positions, not scored
            n_rep += 1
            continue
        if fast and float(z["t"][i]) - t_last < FAST_MIN_GAP_S:
            continue
        t_last = float(z["t"][i])
        idx.append(i)
        r = det([img])[0]
        if det.device.type == "cuda":
            torch.cuda.synchronize()
        t2 = time.perf_counter()
        if len(idx) > WARMUP:  # the first frames include cuDNN kernel selection
            t_decode += t1 - t0
            t_infer += t2 - t1
        r = r[over[r[:, 1].astype(int).clip(0, 1079), r[:, 0].astype(int).clip(0, 1919)] > 0]
        ref = apply_affine(z["A"][i], r[:, :2]) if len(r) else np.zeros((0, 2))
        out.append(np.column_stack([ref, r[:, 2:4]]) if len(r) else np.zeros((0, 4)))
    perf = {
        "device": str(det.device),
        "half_precision": det.half,
        "frames": len(frames),
        "repeated_frames_skipped": n_rep,
        "detector_fps": (len(idx) - WARMUP) / t_infer if t_infer else None,
        "jpeg_decode_ms_per_frame": 1000 * t_decode / max(len(idx) - WARMUP, 1),
        "timing_excludes_first_frames": WARMUP,
        "peak_vram_mb": int(torch.cuda.max_memory_allocated() / 2**20) if det.device.type == "cuda" else None,
    }
    idx = np.array(idx, int)
    return out, z["t"][idx], perf, idx


def in_roi(roi: np.ndarray, px: np.ndarray) -> np.ndarray:
    x = np.round(px[:, 0]).astype(int)
    y = np.round(px[:, 1]).astype(int)
    ok = (x >= 0) & (x < roi.shape[1]) & (y >= 0) & (y < roi.shape[0])
    res = np.zeros(len(px), bool)
    res[ok] = roi[y[ok], x[ok]] > 0
    return res


def frame_reference(geo: ClipGeometry, gtis: dict[str, GtIndex]):
    """gt_frame with a per-time cache: sweeps and the scoring passes look up the same frames many times."""
    memo: dict[float, tuple] = {}

    def at(t: float):
        k = round(float(t), 6)
        if k not in memo:
            memo[k] = gt_frame(geo, gtis, t)
        return memo[k]

    return at


def detection_metrics(geo, gtis, roi, dets, times, score_thr: float = 0.45, ref=None) -> tuple[dict, list]:
    """Per-class recall (by reference class), precision (by predicted class), confusion, per-frame misses."""
    ref = ref or frame_reference(geo, gtis)
    tp_by_gt = {c: 0 for c in CLASSES}
    n_by_gt = {c: 0 for c in CLASSES}
    tp_by_pr = {c: 0 for c in CLASSES}
    n_by_pr = {c: 0 for c in CLASSES}
    conf = np.zeros((len(CLASSES), len(CLASSES)), int)
    errs, per_frame = [], []
    for t, d in zip(times, dets, strict=True):
        d = d[d[:, 3] >= score_thr]
        d = d[in_roi(roi, d[:, :2])] if len(d) else d
        keys, gxy, gvt, _ = ref(t)
        pxy = geo.sim.to_m(d[:, :2]) if len(d) else np.zeros((0, 2))
        pcls = [CLASSES[int(c)] for c in d[:, 2]] if len(d) else []
        m = match(gxy, gvt, pxy)
        for v in gvt:
            n_by_gt[v] += 1
        for c in pcls:
            n_by_pr[c] += 1
        matched_gt = set()
        for i, j, e in m:
            tp_by_gt[gvt[i]] += 1
            tp_by_pr[pcls[j]] += 1
            conf[CLASSES.index(gvt[i]), CLASSES.index(pcls[j])] += 1
            errs.append(e)
            matched_gt.add(i)
        missed = [(keys[i], gvt[i], gxy[i]) for i in range(len(gvt)) if i not in matched_gt]
        fps = [j for j in range(len(pcls)) if j not in {j for _, j, _ in m}]
        per_frame.append({"t": float(t), "n_gt": len(gvt), "missed": missed, "n_fp": len(fps), "n_det": len(pcls)})
    tot_gt, tot_pr = sum(n_by_gt.values()), sum(n_by_pr.values())
    tot_tp = sum(tp_by_gt.values())
    res = {
        "score_threshold": score_thr,
        "matching": "Hungarian on centre distance, gate per reference class (m): " + json.dumps(MATCH_GATE_M),
        "overall": {
            "recall": tot_tp / tot_gt if tot_gt else None,
            "precision": tot_tp / tot_pr if tot_pr else None,
            "n_reference_instances": tot_gt,
            "n_detections": tot_pr,
        },
        "recall_by_reference_class": {
            c: {"recall": tp_by_gt[c] / n_by_gt[c], "n": n_by_gt[c]} for c in CLASSES if n_by_gt[c]
        },
        "precision_by_predicted_class": {
            c: {"precision": tp_by_pr[c] / n_by_pr[c], "n": n_by_pr[c]} for c in CLASSES if n_by_pr[c]
        },
        "two_wheeler_recall": (sum(tp_by_gt[c] for c in TWO) / sum(n_by_gt[c] for c in TWO))
        if sum(n_by_gt[c] for c in TWO)
        else None,
        "class_accuracy_on_matches": float(np.trace(conf) / conf.sum()) if conf.sum() else None,
        "confusion_rows_reference_cols_predicted": {"classes": CLASSES, "counts": conf.tolist()},
        "centre_error_m": {
            "rmse": float(np.sqrt(np.mean(np.square(errs)))) if errs else None,
            "median": float(np.median(errs)) if errs else None,
        },
    }
    return res, per_frame


SWEEP = tuple(round(0.15 + 0.05 * i, 2) for i in range(10))  # 0.15 ... 0.60


def _f1(p, r):
    return 2 * p * r / (p + r) if p and r else 0.0


def threshold_sweep(geo, gtis, roi, dets, times, thresholds=SWEEP, ref=None) -> list[dict]:
    """Detection recall/precision/F1 (overall and two-wheeler) at several score thresholds."""
    ref = ref or frame_reference(geo, gtis)
    rows = []
    for thr in thresholds:
        m, _ = detection_metrics(geo, gtis, roi, dets, times, thr, ref)
        p2 = [m["precision_by_predicted_class"].get(c) for c in TWO]
        n2 = sum(p["n"] for p in p2 if p)
        r2 = m["two_wheeler_recall"]
        pr2 = sum(p["precision"] * p["n"] for p in p2 if p) / n2 if n2 else None
        rows.append(
            {
                "threshold": thr,
                "recall": m["overall"]["recall"],
                "precision": m["overall"]["precision"],
                "f1": _f1(m["overall"]["precision"], m["overall"]["recall"]),
                "two_wheeler_recall": r2,
                "two_wheeler_precision": pr2,
                "two_wheeler_f1": _f1(pr2, r2),
            }
        )
    return rows


def pick_threshold(sweeps: dict[str, list[dict]], exclude: str | None) -> tuple[float, list[str]]:
    """Threshold with the best mean two-wheeler F1 over the clips other than `exclude` (each scored by its own
    held-out model), so a clip's operating point is never chosen on that clip."""
    used = sorted(c for c in sweeps if c != exclude)
    if not used:
        raise ValueError("threshold selection needs the sweep of at least one other clip")
    grid = [r["threshold"] for r in sweeps[used[0]]]
    score = {
        thr: np.mean([next(r["two_wheeler_f1"] for r in sweeps[c] if r["threshold"] == thr) for c in used])
        for thr in grid
    }
    return max(grid, key=lambda thr: (score[thr], -thr)), used


def save_detections(dets, times, idx, path: Path) -> None:
    """Raw detections (score >= the detector threshold) per scored frame, for offline re-analysis."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [np.column_stack([np.full(len(d), k), d]) for k, d in enumerate(dets) if len(d)]
    np.savez_compressed(
        path,
        rows=np.concatenate(rows) if rows else np.zeros((0, 5)),  # k, x_ref_px, y_ref_px, class, score
        t=np.asarray(times),
        frame_index=np.asarray(idx),
    )


# ------------------------------------------------------------------------------------ tracking


def run_tracker(geo, roi, dets, times, cfg=None):
    from nearmiss_video.tracker import Tracker  # noqa: PLC0415

    tr = Tracker(cfg)
    for t, d in zip(times, dets, strict=True):
        d = d[in_roi(roi, d[:, :2])] if len(d) else d
        xy = geo.sim.to_m(d[:, :2]) if len(d) else np.zeros((0, 2))
        tr.step(float(t), xy, [CLASSES[int(c)] for c in d[:, 2]] if len(d) else [], d[:, 3] if len(d) else [])
    return tr.result()


def tracking_metrics(geo, gtis, tracks, times, ref=None) -> dict:
    """CLEAR-MOT style counts on the frames where tracks report positions; ID switches per reference track."""
    ref = ref or frame_reference(geo, gtis)
    pos = {}
    for tr in tracks:
        for t, x, y, _ in tr.history:
            pos.setdefault(round(float(t), 6), []).append((tr.tid, x, y))
    last_id, frames_in_view, frames_matched = {}, {}, {}
    fn = fp = idsw = n_gt = 0
    errs, pairs = [], {}
    for t in times:
        keys, gxy, gvt, _ = ref(t)
        p = pos.get(round(float(t), 6), [])
        pxy = np.array([(x, y) for _, x, y in p]).reshape(-1, 2)
        pid = [i for i, _, _ in p]
        m = match(gxy, gvt, pxy)
        n_gt += len(keys)
        fn += len(keys) - len(m)
        fp += len(pid) - len(m)
        for k in keys:
            frames_in_view[k] = frames_in_view.get(k, 0) + 1
        for i, j, e in m:
            k = keys[i]
            frames_matched[k] = frames_matched.get(k, 0) + 1
            if k in last_id and last_id[k] != pid[j]:
                idsw += 1
            last_id[k] = pid[j]
            errs.append(e)
            pairs.setdefault(pid[j], {}).setdefault(k, 0)
            pairs[pid[j]][k] += 1
    # reference tracks seen for at least 1 s (about 30 frames) count for MT/ML
    long = [k for k, n in frames_in_view.items() if n >= 30]
    cover = np.array([frames_matched.get(k, 0) / frames_in_view[k] for k in long])
    # fragmentation: distinct video ids that cover a reference vehicle for 3+ frames. Unlike the
    # id-switch count, two tracks alternating on one vehicle count once each, not at every alternation;
    # this is what inflates the engine's count of unique two-wheelers
    ids_of = {}
    for pid, d in pairs.items():
        for k, n in d.items():
            if n >= 3:
                ids_of.setdefault(k, set()).add(pid)
    frag = [len(ids_of.get(k, ())) for k in long if k in ids_of]
    dts = np.diff(np.asarray(times, float))
    frame_s = float(np.median(dts)) if len(dts) else 0.0
    return {
        "n_reference_tracks_seen_1s": len(long),
        "n_video_tracks": len(tracks),
        "mota": 1 - (fn + fp + idsw) / n_gt if n_gt else None,
        "false_negatives": fn,
        "false_positives": fp,
        "id_switches": idsw,
        "id_switches_per_reference_track": idsw / len(long) if long else None,
        "fragments_per_reference_track": float(np.mean(frag)) if frag else None,
        "reference_track_seconds": float(sum(frames_in_view[k] for k in long) * frame_s),
        "mostly_tracked_share": float((cover >= 0.8).mean()) if len(cover) else None,
        "partially_tracked_share": float(((cover >= 0.2) & (cover < 0.8)).mean()) if len(cover) else None,
        "mostly_lost_share": float((cover < 0.2).mean()) if len(cover) else None,
        "position_rmse_m": float(np.sqrt(np.mean(np.square(errs)))) if errs else None,
        "position_median_m": float(np.median(errs)) if errs else None,
        "video_to_reference": {tid: max(d, key=d.get) for tid, d in pairs.items()},
    }


# ------------------------------------------------------------------------------- engine tables


def reference_raw(geo: ClipGeometry, gts: dict[str, pd.DataFrame], t0: float, t1: float) -> pd.DataFrame:
    """Reference rows shown by the clip (video time t0..t1), in clip metres and primary-file time."""
    parts = []
    for j, s in enumerate(geo.sites):
        al = geo.als[s]
        a, b = al.csv_time(t0), al.csv_time(t1)
        g = gts[s][(gts[s]["t"] >= a - 1e-9) & (gts[s]["t"] <= b + 1e-9)].copy()
        xy = geo.site_to_clip(s, g[["x", "y"]].to_numpy(float))
        g["x"], g["y"] = xy[:, 0], xy[:, 1]
        g["t"] = geo.video_to_primary_time((g["t"] - al.t_offset) / al.rate)
        g["track_id"] = j * 10_000_000 + g["track_id"]
        parts.append(g[["track_id", "vtype", "t", "x", "y", "speed_ms"]])
    return pd.concat(parts, ignore_index=True)


def write_reference_csv(raw: pd.DataFrame, path: Path) -> Path:
    from nearmiss_video.totable import DATASET_TYPE  # noqa: PLC0415

    out = pd.DataFrame(
        {
            "Track ID": raw["track_id"].astype(int),
            "Type": raw["vtype"].map(DATASET_TYPE),
            "x [m]": raw["x"].round(4),
            "y [m]": raw["y"].round(4),
            "Speed [km/h]": (raw["speed_ms"] * 3.6).round(4),
            "Time [s]": raw["t"].round(4),
        }
    ).sort_values(["Track ID", "Time [s]"])
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, sep=";", index=False, lineterminator="\n")
    return path


def speed_error(ref_tidy: pd.DataFrame, vid_tidy: pd.DataFrame, vid_to_ref: dict) -> dict:
    """|speed| difference on common 0.1 s grid times for video tracks matched to a reference track."""
    r = ref_tidy.set_index(["track_id", "t"])["speed_ms"]
    rows = []
    for tid, key in vid_to_ref.items():
        v = vid_tidy[vid_tidy["track_id"] == tid]
        for t, s in zip(v["t"].round(1), v["speed_ms"], strict=True):
            k = (int(key), float(t))
            if k in r.index:
                rows.append((s, r.loc[k]))
    if not rows:
        return {"n": 0}
    a = np.array(rows, float)
    d = a[:, 0] - a[:, 1]
    moving = a[:, 1] > 1.0
    return {
        "n": int(len(d)),
        "rmse_ms": float(np.sqrt(np.mean(d**2))),
        "median_abs_ms": float(np.median(np.abs(d))),
        "bias_ms": float(np.mean(d)),
        "median_abs_relative_moving": float(np.median(np.abs(d[moving]) / a[moving, 1])) if moving.any() else None,
    }


def compare_engine(ref: pd.DataFrame, vid: pd.DataFrame, out: Path, clip: str) -> dict:
    """Engine on both tables; conflict recall/precision and hotspot agreement on one grid."""
    from nearmiss.config import load_config  # noqa: PLC0415
    from nearmiss.hotspots import hotspot_cells  # noqa: PLC0415
    from nearmiss_video.engine import run_engine  # noqa: PLC0415

    cfg = load_config()
    a = run_engine(ref, f"{clip}_reference", out)
    b = run_engine(vid, f"{clip}_video", out)
    close_m, dt = cfg.metrics.lateral.close_pass_lateral_m, cfg.resample.dt
    grid = a["grid"]
    ca, _ = hotspot_cells(a["events"], ref, cfg.hotspots, close_m, dt, grid=grid)
    cb, _ = hotspot_cells(b["events"], vid, cfg.hotspots, close_m, dt, grid=grid)
    sa = ca.loc[ca["score"] > 0, "score"]
    sb = cb.loc[cb["score"] > 0, "score"]
    union = sa.index.union(sb.index)
    va, vb = sa.reindex(union, fill_value=0), sb.reindex(union, fill_value=0)

    def top(s, k):
        return set(s.sort_values(ascending=False, kind="stable").index[:k])

    ea = a["events"][a["events"]["involves_two_wheeler"]]
    eb = b["events"][b["events"]["involves_two_wheeler"]]
    found = 0
    for _, e in ea.iterrows():
        near = eb[
            (eb["t_start"] <= e["t_end"] + 1.0)
            & (eb["t_end"] >= e["t_start"] - 1.0)
            & (np.hypot(eb["x"] - e["x"], eb["y"] - e["y"]) <= 5.0)
        ]
        found += int(len(near) > 0)
    sm = lambda ev: int(ev["severity"].isin(["serious", "moderate"]).sum())  # noqa: E731
    k3 = min(3, len(sa))
    k10 = min(10, len(sa))
    tau = kendalltau(va, vb).statistic if len(union) >= 3 else None
    return {
        "reference": {"n_events_two_wheeler": int(len(ea)), "serious_moderate": sm(ea), "n_cells_scored": len(sa)},
        "video": {"n_events_two_wheeler": int(len(eb)), "serious_moderate": sm(eb), "n_cells_scored": len(sb)},
        "share_of_reference_events_found": found / len(ea) if len(ea) else None,
        "event_match_rule": "a video two-wheeler event within 5 m and overlapping in time (+-1 s)",
        "top3_overlap": len(top(va, k3) & top(vb, k3)) / k3 if k3 else None,
        "top10_overlap": len(top(va, k10) & top(vb, k10)) / k10 if k10 else None,
        "kendall_tau_cells": None if tau is None or np.isnan(tau) else float(tau),
        "n_cells_union": int(len(union)),
        "caveat": "18 s of video: too few events for a stable hotspot ranking (the engine's own reliability "
        "analysis needs tens of minutes); read together with the full-length simulation.",
    }


# ---------------------------------------------------------------------------------- failures


def save_failures(
    clip: str, per_frame: list, geo, dets, times, idx, out: Path, n: int = 3, work=WORK, score_thr: float = 0.45
) -> list[str]:
    """The frames with the most missed reference vehicles, annotated: missed = red ring, detected = green dot."""
    import cv2  # noqa: PLC0415

    for old in out.glob(f"{clip}_t*.jpg"):  # frames of an earlier run of this clip
        old.unlink()
    z = np.load(work / clip / "labels.npz")
    frames = sorted((work / clip / "frames").glob("*.jpg"))
    order = np.argsort([-len(p["missed"]) for p in per_frame])
    picked, saved = [], []
    for i in order:
        if all(abs(i - j) > 60 for j in picked):  # at least ~2 s apart
            picked.append(int(i))
        if len(picked) == n:
            break
    out.mkdir(parents=True, exist_ok=True)
    for i in picked:
        img = cv2.imread(str(frames[idx[i]]))
        Ainv = cv2.invertAffineTransform(z["A"][idx[i]])
        for _, vt, xy in per_frame[i]["missed"]:
            p = apply_affine(Ainv, geo.sim.to_px(xy))[0]
            cv2.circle(img, (int(p[0]), int(p[1])), 12, (0, 0, 255), 2)
            cv2.putText(img, vt[:5], (int(p[0]) + 12, int(p[1])), 0, 0.45, (0, 0, 255), 1)
        d = dets[i]
        d = d[d[:, 3] >= score_thr] if len(d) else d
        for x, y in apply_affine(Ainv, d[:, :2]) if len(d) else []:
            cv2.circle(img, (int(x), int(y)), 3, (0, 255, 0), -1)
        name = f"{clip}_t{times[i]:05.2f}s_missed{len(per_frame[i]['missed'])}.jpg"
        cv2.imwrite(str(out / name), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        saved.append(name)
    return saved


# ---------------------------------------------------------------------------------------- main


@dataclass
class Detected:
    """First pass of an evaluation: detections on every scored frame, plus the threshold sweep."""

    clip: str
    weights: Path
    out: Path
    geo: ClipGeometry
    gts: dict
    gtis: dict
    roi: np.ndarray
    ref: object
    dets: list
    times: np.ndarray
    idx: np.ndarray
    perf: dict
    sweep: list
    seconds: float


def detect_pass(
    clip: str,
    weights: Path | None,
    device: str = "cuda",
    max_frames: int | None = None,
    fast: bool = False,
    root: Path = OUT,
) -> Detected:
    import cv2  # noqa: PLC0415

    from nearmiss_video.groundtruth import load  # noqa: PLC0415

    weights = Path(weights or WORK / "models" / f"holdout_{clip}.pt")
    # partial (--max-frames, e.g. a CPU timing run) and --fast runs must not overwrite the full run's outputs
    out = Path(root) / clip
    if max_frames is not None:
        out = out / f"partial_{device}_{max_frames}"
    if fast:
        out = out / "fast"
    geo = ClipGeometry.load(clip)
    gts = {s: load(s) for s in geo.sites}
    gtis = {s: GtIndex(g) for s, g in gts.items()}
    roi = cv2.imread(str(WORK / clip / "roi.png"), cv2.IMREAD_GRAYSCALE)
    t0 = time.perf_counter()
    dets, times, perf, idx = detect_clip(clip, weights, device, max_frames, fast=fast)
    perf["fast"] = fast
    save_detections(dets, times, idx, out / "detections.npz")
    ref = frame_reference(geo, gtis)
    sweep = threshold_sweep(geo, gtis, roi, dets, times, ref=ref)
    secs = time.perf_counter() - t0
    return Detected(clip, weights, out, geo, gts, gtis, roi, ref, dets, times, idx, perf, sweep, secs)


def evaluate(
    clip: str,
    weights: Path | None,
    device: str = "cuda",
    max_frames: int | None = None,
    threshold: float = 0.45,
    threshold_rule: str = "fixed",
    detected: Detected | None = None,
) -> dict:
    from nearmiss_video.totable import load_video_tracks, raw_table, to_dataset_csv  # noqa: PLC0415
    from nearmiss_video.tracker import TrackerConfig  # noqa: PLC0415

    dp = detected or detect_pass(clip, weights, device, max_frames)
    geo, gts, gtis, roi, dets, times, idx, out = dp.geo, dp.gts, dp.gtis, dp.roi, dp.dets, dp.times, dp.idx, dp.out
    phase = {"detect_and_sweep": round(dp.seconds, 1)}
    t0 = time.perf_counter()
    det_m, per_frame = detection_metrics(geo, gtis, roi, dets, times, threshold, dp.ref)
    det_m["threshold_rule"] = threshold_rule
    det_m["threshold_sweep"] = dp.sweep
    # the operating threshold is also the tracker's first-stage / birth threshold
    tracks = run_tracker(geo, roi, dets, times, TrackerConfig(high=threshold, low=min(0.15, threshold)))
    trk = tracking_metrics(geo, gtis, tracks, times, dp.ref)
    v2r = trk.pop("video_to_reference")
    phase["detection_and_tracking_metrics"] = round(time.perf_counter() - t0, 1)
    t0 = time.perf_counter()
    t_lo, t_hi = float(times[0]), float(times[-1])
    ref_csv = write_reference_csv(reference_raw(geo, gts, t_lo, t_hi), out / "reference_tracks.csv")
    ref = load_video_tracks(ref_csv, f"{clip}_reference")
    al = geo.primary
    raw = raw_table(tracks)
    raw["t"] = al.rate * raw["t"]  # video time -> primary-file time (offset added by t_shift)
    vid_csv = to_dataset_csv(raw, out / "video_tracks.csv", t_shift=al.t_offset)
    vid = load_video_tracks(vid_csv, f"{clip}_video")
    # speeds compared in primary-file time: map reference keys to their rows in `ref`
    spd = speed_error(ref, vid, v2r)
    phase["tables_and_speed"] = round(time.perf_counter() - t0, 1)
    t0 = time.perf_counter()
    eng = compare_engine(ref, vid, out / "engine", clip)
    phase["engine_comparison"] = round(time.perf_counter() - t0, 1)
    fails = []
    if out == OUT / clip:  # full runs only
        fails = save_failures(
            clip, per_frame, geo, dets, times, idx, ROOT / "docs" / "video_failure_cases", score_thr=threshold
        )
    res = {
        "clip": clip,
        "weights": dp.weights.name,
        "reference_files": geo.sites,
        "video_window_s": [t_lo, t_hi],
        "primary_file_window_s": [float(al.csv_time(t_lo)), float(al.csv_time(t_hi))],
        "detection": det_m,
        "tracking": trk,
        "speed_error": spd,
        "engine_comparison": eng,
        "performance": dp.perf,
        "failure_frames": fails,
        "phase_seconds": phase,
        "runtime_s": round(sum(phase.values()), 1),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return res


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--clip", nargs="+", default=list(CLIPS))
    ap.add_argument("--weights", type=Path, default=None, help="default: the model trained without this clip")
    ap.add_argument("--device", default="cuda", choices=["cuda", "cpu"])
    ap.add_argument("--max-frames", type=int, default=None)
    ap.add_argument(
        "--threshold",
        default="cv",
        help="detection score threshold, or 'cv' (default): for each clip, the threshold with the best\n"
        "two-wheeler F1 on the OTHER clips listed (needs at least two clips)",
    )
    ap.add_argument("--fast", action="store_true", help="frames at least 0.09 s apart, as run.py --fast")
    ap.add_argument("--out-root", type=Path, default=OUT, help=f"output folder (default {OUT.relative_to(ROOT)})")
    args = ap.parse_args(argv)
    passes = {
        c: detect_pass(c, args.weights, args.device, args.max_frames, args.fast, args.out_root) for c in args.clip
    }
    sweeps = {c: p.sweep for c, p in passes.items()}
    if args.threshold == "cv" and len(sweeps) > 1:
        shipped, used = pick_threshold(sweeps, exclude=None)
        doc = {
            "rule": "best mean two-wheeler F1 over the clips' held-out sweeps",
            "per_clip": {c: pick_threshold(sweeps, exclude=c)[0] for c in sweeps},
            "all_clips": shipped,
            "clips": used,
            "fast": args.fast,
            "max_frames": args.max_frames,
        }
        name = "thresholds_fast.json" if args.fast else "thresholds.json"
        if args.max_frames is None:
            args.out_root.mkdir(parents=True, exist_ok=True)
            (args.out_root / name).write_text(json.dumps(doc, indent=1), encoding="utf-8")
        print(json.dumps(doc), flush=True)
    for c in args.clip:
        if args.threshold == "cv":
            thr, used = pick_threshold(sweeps, exclude=c)
            rule = "best mean two-wheeler F1 on " + ", ".join(used) + f" (each with its own held-out model): {thr}"
        else:
            thr, rule = float(args.threshold), "fixed"
        r = evaluate(c, None, threshold=thr, threshold_rule=rule, detected=passes.pop(c))
        brief = {k: r[k] for k in ("clip", "runtime_s")}
        brief["threshold"] = thr
        brief["recall"] = r["detection"]["overall"]["recall"]
        brief["precision"] = r["detection"]["overall"]["precision"]
        brief["two_wheeler_recall"] = r["detection"]["two_wheeler_recall"]
        brief["mota"] = r["tracking"]["mota"]
        print(json.dumps(brief), flush=True)


if __name__ == "__main__":
    main()
