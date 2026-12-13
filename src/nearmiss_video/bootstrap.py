"""Stabilise a clip and extract moving blobs per frame (input to the alignment search).

    python -m nearmiss_video.bootstrap --clip Del4

Writes <work>/<clip>/bootstrap.npz: per-frame time, registration to frame 0, inlier count, and the
moving blobs in reference-frame pixels; plus background.jpg and a drift summary in stab.json.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from nearmiss_video import motion, video
from nearmiss_video.clips import CLIPS
from nearmiss_video.stabilize import Stabilizer, drift_px

ROOT = Path(__file__).resolve().parents[2]
VIDEO_DIR = ROOT / "data" / "raw" / "videos"
WORK = ROOT / "data" / "raw" / "video_work"


def run(clip_name: str, video_dir: Path = VIDEO_DIR, work: Path = WORK) -> dict:
    import cv2  # noqa: PLC0415

    clip = CLIPS[clip_name]
    path = video_dir / clip.file
    info = video.probe(path)
    out = work / clip_name
    out.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()

    first = next(video.frames(path))[2]
    mask = video.overlay_mask(first.shape, clip.overlays)
    stab = Stabilizer(first, mask)
    ts, As, inl, oks = [], [], [], []
    sample_every = max(info.n_frames // 60, 1)
    samples = []
    for i, t, img in video.frames(path):
        r = stab.register(img)
        ts.append(t)
        As.append(r.A)
        inl.append(r.n_inliers)
        oks.append(r.ok)
        if i % sample_every == 0:
            samples.append(cv2.warpAffine(img, r.A, (info.width, info.height), borderMode=cv2.BORDER_REPLICATE))
    As = np.array(As)
    bg = motion.median_background(samples)
    cv2.imwrite(str(out / "background.jpg"), bg, [cv2.IMWRITE_JPEG_QUALITY, 92])

    rows, body = [], []
    for (i, t, img), A in zip(video.frames(path), As, strict=False):
        w = cv2.warpAffine(img, A, (info.width, info.height), borderMode=cv2.BORDER_REPLICATE)
        valid = cv2.warpAffine(mask, A, (info.width, info.height), flags=cv2.INTER_NEAREST)
        rows += [(i, t, x, y, a) for x, y, a in motion.blobs(w, bg, valid)]
        body += [(i, t, x, y, a) for x, y, a in motion.blobs(w, bg, valid, shadow_free=True)]
    drift = np.array([drift_px(A, info.width, info.height) for A in As])
    stats = {
        "clip": clip_name,
        "n_frames": len(ts),
        "duration_s": round(ts[-1] - ts[0], 3),
        "frame_dt_ms": {
            "min": round(float(np.diff(ts).min() * 1000), 2),
            "median": round(float(np.median(np.diff(ts)) * 1000), 2),
            "max": round(float(np.diff(ts).max() * 1000), 2),
        },
        "registration_failures": int((~np.array(oks)).sum()),
        "inliers_median": int(np.median(inl)),
        "drift_px_max": round(float(drift.max()), 2),
        "drift_px_p50": round(float(np.median(drift)), 2),
        "rotation_deg_max": round(float(np.degrees(np.abs(np.arctan2(As[:, 1, 0], As[:, 0, 0]))).max()), 4),
        "scale_change_max": round(float(np.abs(np.hypot(As[:, 0, 0], As[:, 1, 0]) - 1).max()), 5),
        "runtime_s": round(time.perf_counter() - t_start, 1),
    }
    np.savez_compressed(
        out / "bootstrap.npz",
        t=np.array(ts),
        A=As,
        inliers=np.array(inl),
        blobs=np.array(rows, float).reshape(-1, 5),
        body=np.array(body, float).reshape(-1, 5),
    )
    (out / "stab.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    return stats


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clip", choices=list(CLIPS), nargs="+", default=list(CLIPS))
    args = ap.parse_args(argv)
    for c in args.clip:
        print(json.dumps(run(c)), flush=True)


if __name__ == "__main__":
    main()
