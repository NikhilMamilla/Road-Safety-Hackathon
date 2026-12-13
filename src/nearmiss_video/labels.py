"""Pseudo-labels for the detector: aligned reference trajectories projected into every frame.

    python -m nearmiss_video.labels --clip Del4

For each frame, every reference vehicle (from the clip's direction files) is projected from metres
to reference pixels (alignment similarity) and then into that frame's own pixels (inverse of the
stabilisation). The region the reference files cover (their carriageways, from the whole recording)
becomes the region-of-interest mask: outside it, vehicles exist but are not in any CSV, so training
ignores those pixels and evaluation ignores detections there.

Writes <work>/<clip>/frames/*.jpg (decoded once, for fast training) and labels.npz.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from nearmiss_video.align import Alignment, GtIndex
from nearmiss_video.clips import CLIPS
from nearmiss_video.stabilize import apply_affine

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "data" / "raw" / "video_work"
VIDEO_DIR = ROOT / "data" / "raw" / "videos"

CLASSES = ["two_wheeler", "car", "three_wheeler", "bus", "heavy", "medium", "bicycle", "pedestrian"]
CLASS_INDEX = {c: i for i, c in enumerate(CLASSES)}


@dataclass
class SiteAlignment:
    site: str
    alignment: Alignment


def clip_alignments(clip_name: str, work: Path = WORK) -> list[SiteAlignment]:
    """One alignment per direction file. Shared-frame clips use the combined (both-direction) fit."""
    clip = CLIPS[clip_name]
    d = work / clip_name
    if clip.shared_frame and (d / "align_combined.json").exists():
        al = Alignment.from_dict(json.loads((d / "align_combined.json").read_text(encoding="utf-8")))
        return [SiteAlignment(s, al) for s in clip.gt_sites]
    out = []
    for s in clip.gt_sites:
        p = d / f"align_{s}.json"
        if not p.exists():
            raise FileNotFoundError(f"{p} missing: run python -m nearmiss_video.align_clip --clip {clip_name}")
        out.append(SiteAlignment(s, Alignment.from_dict(json.loads(p.read_text(encoding="utf-8")))))
    return out


def roi_mask(
    gts: dict[str, pd.DataFrame], als: list[SiteAlignment], shape=(1080, 1920), dilate_m: float = 1.5
) -> np.ndarray:
    """uint8 mask (reference pixels): 255 where any reference file has vehicle centres, dilated."""
    import cv2  # noqa: PLC0415

    m = np.zeros(shape, np.uint8)
    for sa in als:
        g = gts[sa.site]
        xy = g[["x", "y"]].to_numpy(float)[:: max(len(g) // 400000, 1)]
        px = np.round(sa.alignment.sim.to_px(xy)).astype(int)
        ok = (px[:, 0] >= 0) & (px[:, 0] < shape[1]) & (px[:, 1] >= 0) & (px[:, 1] < shape[0])
        m[px[ok, 1], px[ok, 0]] = 255
    r = max(int(round(dilate_m * sa.alignment.sim.px_per_m)), 1)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31)))
    return cv2.dilate(m, k)


def frame_labels(
    t_video: float, A: np.ndarray, gtis: dict[str, GtIndex], als: list[SiteAlignment]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(xy_frame_px (n,2), class index (n,), track key (n,) as site*1e7+id, speed m/s) for one frame."""
    import cv2  # noqa: PLC0415

    Ainv = cv2.invertAffineTransform(A)
    xs, cs, ks, sp = [], [], [], []
    for j, sa in enumerate(als):
        ids, xy, vt, speed = gtis[sa.site].at(float(sa.alignment.csv_time(t_video)))
        if len(xy) == 0:
            continue
        ref = sa.alignment.sim.to_px(xy)
        xs.append(apply_affine(Ainv, ref))
        cs.append(np.array([CLASS_INDEX[v] for v in vt], int))
        ks.append(j * 10_000_000 + ids.astype(np.int64))
        sp.append(speed)
    if not xs:
        return np.zeros((0, 2)), np.zeros(0, int), np.zeros(0, np.int64), np.zeros(0)
    return np.vstack(xs), np.concatenate(cs), np.concatenate(ks), np.concatenate(sp)


def build(clip_name: str, work: Path = WORK, video_dir: Path = VIDEO_DIR, write_frames: bool = True) -> dict:
    import cv2  # noqa: PLC0415

    from nearmiss_video import video  # noqa: PLC0415
    from nearmiss_video.groundtruth import load  # noqa: PLC0415

    clip = CLIPS[clip_name]
    d = work / clip_name
    boot = np.load(d / "bootstrap.npz")
    als = clip_alignments(clip_name, work)
    gts = {s: load(s) for s in clip.gt_sites}
    gtis = {s: GtIndex(g) for s, g in gts.items()}
    roi = roi_mask(gts, als)
    cv2.imwrite(str(d / "roi.png"), roi)
    fdir = d / "frames"
    fdir.mkdir(exist_ok=True)
    rows = []
    for (i, t, img), A in zip(video.frames(video_dir / clip.file), boot["A"], strict=False):
        if write_frames and not (fdir / f"{i:05d}.jpg").exists():
            cv2.imwrite(str(fdir / f"{i:05d}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
        xy, c, k, sp = frame_labels(t, A, gtis, als)
        for (x, y), cc, kk, ss in zip(xy, c, k, sp, strict=True):
            rows.append((i, t, x, y, cc, kk, ss))
    arr = np.array(rows, float).reshape(-1, 7)
    np.savez_compressed(d / "labels.npz", labels=arr, A=boot["A"], t=boot["t"])
    counts = {CLASSES[int(c)]: int(n) for c, n in zip(*np.unique(arr[:, 4], return_counts=True), strict=True)}
    return {"clip": clip_name, "frames": int(len(boot["t"])), "labels": int(len(arr)), "per_class": counts}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clip", nargs="+", default=list(CLIPS))
    args = ap.parse_args(argv)
    for c in args.clip:
        print(json.dumps(build(c)), flush=True)


if __name__ == "__main__":
    main()
