"""Video -> engine-ready trajectories, for a nadir (top-down) drone video.

    python -m nearmiss_video.run --video site.mp4 --out out/site --calibration calib.json --device cuda
    python -m nearmiss_video.run --video data/raw/videos/Del4.mp4 --out out/del4 --clip Del4

Steps: register every frame to the first one (stabilisation), detect vehicle centres, convert pixels
to metres with the calibration, track (ByteTrack-style), and write a dataset-format CSV that the
engine's own loader (nearmiss.io.load_tracks) reads: class-default footprints, 0.1 s grid, validation.

Calibration (JSON), one of:
  {"px_per_m": 10.8}                                  nadir view, scale only (x right, y up)
  {"points": [{"px": [u, v], "m": [x, y]}, ...]}      2-3 points: similarity; 4 or more: homography
--clip NAME uses a published sample clip's computed alignment instead (the CSVs' own frame).

Resumable: the video is cut into time chunks (--chunk-s); each chunk's registrations and detections
are saved under <out>/chunks/ and a restarted run skips the chunks already there. --fast processes
about 10 frames/s (the engine works on a 0.1 s grid) and registers at quarter resolution.
Screen recordings repeat frames under new timestamps; repeats are skipped (they carry stale positions).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from nearmiss_video.labels import CLASSES, WORK

DEFAULT_WEIGHTS = WORK / "models" / "holdout_none.pt"
# a frame is a repeat of the previous one when fewer than this share of pixels changed by > 8 grey levels
# (quarter resolution); measured on the sample clips: repeats <= 0.0004, new frames >= 0.010
REPEAT_SHARE = 0.002
FAST_MIN_GAP_S = 0.09  # --fast: keep frames at least this far apart (about 11 per second)


# --------------------------------------------------------------------------------- calibration


class Calibration:
    """Reference-frame pixels -> metres: a similarity, or a homography for an oblique view."""

    def __init__(self, kind: str, sim=None, H: np.ndarray | None = None, source: str = ""):
        self.kind, self.sim, self.H, self.source = kind, sim, H, source

    def to_m(self, px: np.ndarray) -> np.ndarray:
        px = np.asarray(px, float).reshape(-1, 2)
        if self.kind == "similarity":
            return self.sim.to_m(px)
        p = np.column_stack([px, np.ones(len(px))]) @ self.H.T
        return p[:, :2] / p[:, 2:3]

    @property
    def px_per_m(self) -> float:
        """Scale at the image centre (used for nothing metric; reported for checking)."""
        c = np.array([[960.0, 540.0], [961.0, 540.0]])
        return 1.0 / float(np.linalg.norm(np.diff(self.to_m(c), axis=0)))

    def describe(self) -> dict:
        d = {"kind": self.kind, "source": self.source, "px_per_m_at_centre": round(self.px_per_m, 4)}
        if self.sim is not None:
            d["similarity"] = self.sim.as_dict()
        if self.H is not None:
            d["homography"] = self.H.tolist()
        return d

    @classmethod
    def from_file(cls, path: str | Path, height: int) -> Calibration:
        from nearmiss_video.align import Similarity, fit_similarity  # noqa: PLC0415

        spec = json.loads(Path(path).read_text(encoding="utf-8"))
        if "px_per_m" in spec:
            s = 1.0 / float(spec["px_per_m"])
            if not math.isfinite(s) or s <= 0:
                raise ValueError("px_per_m must be a positive number")
            # y up: reflect the pixel rows, origin at the bottom-left corner of the first frame
            return cls("similarity", Similarity(s, 0.0, 0.0, height * s, True), source=str(path))
        pts = spec.get("points")
        if not isinstance(pts, list) or len(pts) < 2:
            raise ValueError("calibration needs px_per_m or at least 2 points [{px: [u, v], m: [x, y]}]")
        px = np.array([p["px"] for p in pts], float)
        m = np.array([p["m"] for p in pts], float)
        if len(pts) >= 4:
            import cv2  # noqa: PLC0415

            H, _ = cv2.findHomography(px, m, 0)
            if H is None:
                raise ValueError("calibration points are degenerate (collinear?)")
            return cls("homography", H=H, source=str(path))
        fits = [fit_similarity(px, m, r) for r in (False, True)]
        err = [float(np.abs(f.to_m(px) - m).sum()) for f in fits]
        return cls("similarity", fits[int(np.argmin(err))], source=str(path))

    @classmethod
    def from_clip(cls, clip: str) -> Calibration:
        from nearmiss_video.evaluate import ClipGeometry  # noqa: PLC0415

        geo = ClipGeometry.load(clip)
        return cls("similarity", geo.sim, source=f"alignment of clip {clip} to {geo.sites[0]}")


# ---------------------------------------------------------------------------------- utilities


def small_gray(bgr: np.ndarray) -> np.ndarray:
    import cv2  # noqa: PLC0415

    return cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)


def is_repeat(prev_small: np.ndarray | None, small: np.ndarray) -> bool:
    if prev_small is None:
        return False
    d = np.abs(small.astype(np.int16) - prev_small.astype(np.int16))
    return float((d > 8).mean()) < REPEAT_SHARE


def peak_rss_mb() -> float | None:
    try:
        import psutil  # noqa: PLC0415

        mi = psutil.Process().memory_info()
        return round(getattr(mi, "peak_wset", mi.rss) / 2**20, 1)
    except ImportError:
        pass
    try:
        import resource  # noqa: PLC0415

        kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(kb / (2**20 if sys.platform == "darwin" else 2**10), 1)
    except ImportError:
        return None


def parse_box(s: str) -> tuple[int, int, int, int]:
    v = [int(x) for x in s.split(",")]
    if len(v) != 4 or v[2] <= v[0] or v[3] <= v[1]:
        raise argparse.ArgumentTypeError("box is x0,y0,x1,y1 with x1 > x0 and y1 > y0")
    return v[0], v[1], v[2], v[3]


# ------------------------------------------------------------------------------------- chunks


def process_chunk(video_path, t0, t1, stab, det, over, roi, fast, timers) -> dict:
    """Register and detect every new frame in [t0, t1); detections in reference pixels."""
    from nearmiss_video import video  # noqa: PLC0415
    from nearmiss_video.stabilize import apply_affine  # noqa: PLC0415

    ts, As, oks, rows = [], [], [], []
    prev, t_last, n_seen, n_repeat = None, -1e9, 0, 0
    clock = time.perf_counter()
    for _, t, img in video.frames(video_path, t0, t1):
        n_seen += 1
        sm = small_gray(img)
        rep = is_repeat(prev, sm)
        prev = sm
        if rep:
            n_repeat += 1
        if rep or t - t_last < (FAST_MIN_GAP_S if fast else 0.0):
            continue
        t_last = t
        now = time.perf_counter()
        timers["decode"] += now - clock
        reg = stab.register(img)
        clock2 = time.perf_counter()
        timers["register"] += clock2 - now
        d = det([img])[0]
        if det.device.type == "cuda":
            import torch  # noqa: PLC0415

            torch.cuda.synchronize()
        clock = time.perf_counter()
        timers["detect"] += clock - clock2
        if len(d):
            d = d[
                over[d[:, 1].astype(int).clip(0, over.shape[0] - 1), d[:, 0].astype(int).clip(0, over.shape[1] - 1)] > 0
            ]
        if len(d):
            ref = apply_affine(reg.A, d[:, :2])
            if roi is not None:
                x = np.round(ref[:, 0]).astype(int)
                y = np.round(ref[:, 1]).astype(int)
                ok = (x >= 0) & (x < roi.shape[1]) & (y >= 0) & (y < roi.shape[0])
                ok[ok] = roi[y[ok], x[ok]] > 0
                ref, d = ref[ok], d[ok]
            k = len(ts)
            rows.append(np.column_stack([np.full(len(d), k), ref, d[:, 2:4]]))
        ts.append(t)
        As.append(reg.A)
        oks.append(reg.ok)
    return {
        "t": np.array(ts, float),
        "A": np.array(As, float).reshape(-1, 2, 3),
        "ok": np.array(oks, bool),
        "det": np.vstack(rows) if rows else np.zeros((0, 5)),
        "n_seen": np.array(n_seen),
        "n_repeat": np.array(n_repeat),
    }


def run(args) -> dict:
    import cv2  # noqa: PLC0415

    from nearmiss_video import video  # noqa: PLC0415
    from nearmiss_video.clips import CLIPS  # noqa: PLC0415
    from nearmiss_video.detector import Detector  # noqa: PLC0415
    from nearmiss_video.stabilize import Stabilizer  # noqa: PLC0415
    from nearmiss_video.totable import load_video_tracks, raw_table, to_dataset_csv  # noqa: PLC0415
    from nearmiss_video.tracker import Tracker, TrackerConfig  # noqa: PLC0415
    from nearmiss_video.video import overlay_mask  # noqa: PLC0415

    t_start = time.perf_counter()
    out = Path(args.out)
    (out / "chunks").mkdir(parents=True, exist_ok=True)
    info = video.probe(args.video)
    overlays = list(args.mask or [])
    roi = None
    if args.clip:
        overlays += list(CLIPS[args.clip].overlays)
        roi_path = WORK / args.clip / "roi.png"
        if args.roi is None and roi_path.exists():
            roi = cv2.imread(str(roi_path), cv2.IMREAD_GRAYSCALE)
        calib = Calibration.from_clip(args.clip)
    else:
        calib = Calibration.from_file(args.calibration, info.height)
    if args.roi:
        roi = cv2.imread(str(args.roi), cv2.IMREAD_GRAYSCALE)
        if roi is None:
            raise FileNotFoundError(args.roi)
    weights = Path(args.weights) if args.weights else DEFAULT_WEIGHTS
    if not weights.exists():
        raise FileNotFoundError(f"{weights} not found: train one with python -m nearmiss_video.train --holdout none")

    over = overlay_mask((info.height, info.width), overlays)
    first = next(video.frames(args.video, 0.0, None))[2]
    stab = Stabilizer(first, over, scale=0.25 if args.fast else 0.5, n_features=2000 if args.fast else 4000)
    det = Detector(str(weights), device=args.device, threshold=0.15)
    if det.device.type == "cuda":
        import torch  # noqa: PLC0415

        torch.cuda.reset_peak_memory_stats()

    t_end = min(args.t1 or info.duration_s, info.duration_s) if info.duration_s else (args.t1 or 1e9)
    n_chunks = max(1, math.ceil((t_end - args.t0) / args.chunk_s))
    timers = {"decode": 0.0, "register": 0.0, "detect": 0.0}
    chunks, reused, new_frames = [], 0, 0
    for k in range(n_chunks):
        a = args.t0 + k * args.chunk_s
        b = min(a + args.chunk_s, t_end)
        path = out / "chunks" / f"chunk_{k:04d}_{a:09.3f}_{b:09.3f}.npz"
        if path.exists():
            reused += 1
        else:
            res = process_chunk(args.video, a, b, stab, det, over, roi, args.fast, timers)
            tmp = path.with_suffix(".tmp.npz")
            np.savez_compressed(tmp, **res)
            tmp.replace(path)  # a chunk exists only once complete: an interrupted run redoes it
            new_frames += len(res["t"])
            print(f"chunk {k + 1}/{n_chunks} [{a:.1f}, {b:.1f}) s: {len(res['t'])} frames", flush=True)
        chunks.append(np.load(path))

    t_track = time.perf_counter()
    cfg = TrackerConfig()
    if args.score_threshold is not None:
        cfg = TrackerConfig(high=args.score_threshold, low=min(cfg.low, args.score_threshold))
    tr = Tracker(cfg)
    n_frames = n_seen = n_repeat = n_reg_fail = 0
    for z in chunks:
        n_seen += int(z["n_seen"])
        n_repeat += int(z["n_repeat"])
        n_reg_fail += int((~z["ok"]).sum())
        det_rows = z["det"]
        for i, t in enumerate(z["t"]):
            d = det_rows[det_rows[:, 0] == i]
            xy = calib.to_m(d[:, 1:3]) if len(d) else np.zeros((0, 2))
            tr.step(float(t) + args.t_offset, xy, [CLASSES[int(c)] for c in d[:, 3]], d[:, 4])
            n_frames += 1
    tracks = tr.result()
    raw = raw_table(tracks)
    if raw.empty:
        raise RuntimeError("no confirmed track: check the calibration, ROI and video")
    raw.to_csv(out / "tracks_raw.csv", index=False)
    csv = to_dataset_csv(raw, out / "tracks.csv")
    site = args.site or Path(args.video).stem
    table = load_video_tracks(csv, site)
    timers["track_and_table"] = time.perf_counter() - t_track

    summary = {"engine": None}
    if args.engine:
        from nearmiss_video.engine import run_engine  # noqa: PLC0415

        eng = run_engine(table, site, out / "engine")
        summary["engine"] = {
            "events": int(len(eng["events"])),
            "events_two_wheeler": int(eng["events"]["involves_two_wheeler"].sum()) if len(eng["events"]) else 0,
            "results_dir": str(out / "engine" / site),
        }

    processed = sum(len(z["t"]) for z in chunks)
    new_s = timers["decode"] + timers["register"] + timers["detect"]
    vram = None
    if det.device.type == "cuda":
        import torch  # noqa: PLC0415

        vram = int(torch.cuda.max_memory_allocated() / 2**20)
    report = {
        "video": str(args.video),
        "video_info": info.__dict__,
        "site": site,
        "weights": weights.name,
        "device": str(det.device),
        "half_precision": det.half,
        "fast": bool(args.fast),
        "score_threshold": cfg.high,
        "calibration": calib.describe(),
        "roi": "file" if args.roi else ("clip" if roi is not None else None),
        "overlays_masked": overlays,
        "frames_decoded": n_seen,
        "repeated_frames_skipped": n_repeat,
        "frames_processed": processed,
        "registration_failures": n_reg_fail,
        "chunks": n_chunks,
        "chunks_reused": reused,
        "tracks_confirmed": len(tracks),
        "tracks_in_table": int(table["track_id"].nunique()),
        "table_rows": int(len(table)),
        "seconds": {k: round(v, 2) for k, v in timers.items()},
        "processed_fps_this_run": round(new_frames / new_s, 2) if new_s and new_frames else None,
        "peak_vram_mb": vram,
        "peak_ram_mb": peak_rss_mb(),
        "wall_s": round(time.perf_counter() - t_start, 2),
        **summary,
    }
    (out / "run.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    return report


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", default="cuda", choices=["cuda", "cpu"])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--calibration", help="JSON: px_per_m, or pixel/metre point pairs")
    src.add_argument("--clip", help="a published sample clip: use its computed alignment, overlays and ROI")
    ap.add_argument("--weights", default=None, help=f"detector weights (default {DEFAULT_WEIGHTS.name})")
    ap.add_argument("--roi", default=None, help="PNG mask in first-frame pixels: white = analyse")
    ap.add_argument("--mask", type=parse_box, action="append", help="screen-fixed overlay x0,y0,x1,y1 (repeatable)")
    ap.add_argument("--fast", action="store_true", help="about 10 frames/s and cheaper registration")
    ap.add_argument(
        "--score-threshold",
        type=float,
        default=None,
        help="detection score that can start or lead a track (default: the cross-validated value in tracker.py)",
    )
    ap.add_argument("--chunk-s", type=float, default=60.0)
    ap.add_argument("--t0", type=float, default=0.0)
    ap.add_argument("--t1", type=float, default=None)
    ap.add_argument("--t-offset", type=float, default=0.0, help="added to every output time")
    ap.add_argument("--site", default=None, help="site name for the engine (default: video file name)")
    ap.add_argument("--engine", action="store_true", help="also run the near-miss engine on the result")
    return ap


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    if args.chunk_s <= 0:
        raise SystemExit("--chunk-s must be positive")
    if args.clip:
        from nearmiss_video.clips import CLIPS  # noqa: PLC0415

        if args.clip not in CLIPS:
            raise SystemExit(f"--clip must be one of {list(CLIPS)}")
    rep = run(args)
    brief = {
        k: rep[k] for k in ("frames_processed", "tracks_in_table", "processed_fps_this_run", "peak_vram_mb", "wall_s")
    }
    print(json.dumps(brief))


if __name__ == "__main__":
    main()
