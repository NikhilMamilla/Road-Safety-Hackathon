"""Train the centre-point detector on pseudo-labels, leaving one clip out.

    python -m nearmiss_video.train --holdout Del4          # trains on Del2 + NDA, for scoring on Del4
    python -m nearmiss_video.train --holdout none          # all three clips (the model shipped for demos)

Needs python -m nearmiss_video.labels first. Writes <work>/models/holdout_<clip>.pt and a JSON log.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

from nearmiss_video.clips import CLIPS
from nearmiss_video.labels import WORK, clip_alignments

CROP = 512


class ClipData:
    def __init__(self, clip: str, work: Path = WORK):
        import cv2  # noqa: PLC0415

        d = work / clip
        z = np.load(d / "labels.npz")
        self.labels, self.A = z["labels"], z["A"]
        self.frames = sorted((d / "frames").glob("*.jpg"))
        self.roi_ref = cv2.imread(str(d / "roi.png"), cv2.IMREAD_GRAYSCALE)
        self.px_per_m = clip_alignments(clip, work)[0].alignment.sim.px_per_m
        self.by_frame = {}
        order = np.argsort(self.labels[:, 0], kind="stable")
        f = self.labels[order, 0].astype(int)
        for i in np.unique(f):
            sl = order[np.searchsorted(f, i) : np.searchsorted(f, i, side="right")]
            self.by_frame[int(i)] = self.labels[sl]
        self.overlays = CLIPS[clip].overlays


def photometric(crop: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Flight-to-flight appearance changes: white balance, saturation, exposure, softness (uint8 BGR in/out)."""
    import cv2  # noqa: PLC0415

    x = crop.astype(np.float32)
    x *= rng.uniform(0.88, 1.12, 3)  # per-channel gain (white balance)
    grey = x.mean(axis=2, keepdims=True)
    x = grey + (x - grey) * rng.uniform(0.6, 1.3)  # saturation
    x = x * rng.uniform(0.8, 1.2) + rng.uniform(-20, 20)  # contrast, brightness
    if rng.random() < 0.3:  # softer picture: lower bitrate or focus
        x = cv2.GaussianBlur(x, (0, 0), float(rng.uniform(0.5, 1.2)))
    return np.clip(x, 0, 255).astype(np.uint8)


def _sample(data: ClipData, rng: np.random.Generator):
    import cv2  # noqa: PLC0415

    from nearmiss_video.detector import STRIDE, make_targets  # noqa: PLC0415
    from nearmiss_video.video import overlay_mask  # noqa: PLC0415

    fi = int(rng.integers(len(data.frames)))
    img = cv2.imread(str(data.frames[fi]))
    h, w = img.shape[:2]
    Ainv = cv2.invertAffineTransform(data.A[fi])
    roi = cv2.warpAffine(data.roi_ref, Ainv, (w, h), flags=cv2.INTER_NEAREST)
    roi &= overlay_mask(img.shape, data.overlays)
    lab = data.by_frame.get(fi, np.zeros((0, 7)))
    # scale jitter, log-uniform 0.75-1.33: the sample flights span 10-12 px/m and a new site's altitude
    # differs again; +-10% left the held-out clips' two-wheelers below the training size range
    s = float(np.exp(rng.uniform(np.log(0.75), np.log(1.33))))
    size = int(round(CROP / s))
    ys, xs = np.nonzero(roi[::8, ::8])
    k = int(rng.integers(len(ys)))
    cx = int(np.clip(xs[k] * 8 + rng.integers(-64, 65), size // 2, w - size // 2))
    cy = int(np.clip(ys[k] * 8 + rng.integers(-64, 65), size // 2, h - size // 2))
    x0, y0 = cx - size // 2, cy - size // 2
    crop = cv2.resize(img[y0 : y0 + size, x0 : x0 + size], (CROP, CROP), interpolation=cv2.INTER_LINEAR)
    m = cv2.resize(roi[y0 : y0 + size, x0 : x0 + size], (CROP, CROP), interpolation=cv2.INTER_NEAREST)
    xy = (lab[:, 2:4] - [x0, y0]) * (CROP / size)
    cls = lab[:, 4].astype(int)
    inside = (xy[:, 0] >= 0) & (xy[:, 0] < CROP) & (xy[:, 1] >= 0) & (xy[:, 1] < CROP)
    xy, cls = xy[inside], cls[inside]
    if rng.random() < 0.5:
        crop, m, xy[:, 0] = crop[:, ::-1], m[:, ::-1], CROP - 1 - xy[:, 0]
    if rng.random() < 0.5:
        crop, m, xy[:, 1] = crop[::-1], m[::-1], CROP - 1 - xy[:, 1]
    crop = photometric(np.ascontiguousarray(crop), rng)
    hm, cells, offs = make_targets(xy, cls, (CROP, CROP), data.px_per_m * CROP / size)
    weight = (m[::STRIDE, ::STRIDE] > 0).astype(np.float32)[None]
    return crop, hm, weight, cells, offs


def train(holdout: str, iters: int = 2500, batch: int = 8, lr: float = 5e-4, seed: int = 0, work: Path = WORK) -> Path:
    from collections import deque  # noqa: PLC0415
    from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415

    import torch  # noqa: PLC0415

    from nearmiss_video.detector import build_model, focal_loss, to_tensor  # noqa: PLC0415

    clips = [c for c in CLIPS if c != holdout]
    data = [ClipData(c, work) for c in clips]
    torch.manual_seed(seed)
    torch.backends.cudnn.benchmark = True
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    def make_batch(i: int):
        # one generator per batch: the same crops whatever order the threads finish in
        r = np.random.default_rng([seed, i])
        return [_sample(data[int(r.integers(len(data)))], r) for _ in range(batch)]

    # batches are prepared in threads while the GPU trains (JPEG decode and resize release the GIL)
    pool = ThreadPoolExecutor(4)
    ahead = deque(pool.submit(make_batch, i) for i in range(min(6, iters)))
    model = build_model(pretrained=True).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda i: min(1.0, (i + 1) / 200) * 0.5 * (1 + math.cos(math.pi * min(i, iters) / iters))
    )
    scaler = torch.amp.GradScaler(enabled=dev.type == "cuda")
    log, t0 = [], time.perf_counter()
    model.train()
    for it in range(iters):
        samples = ahead.popleft().result()
        if it + len(ahead) + 1 < iters:
            ahead.append(pool.submit(make_batch, it + len(ahead) + 1))
        x = torch.cat([to_tensor(s[0]) for s in samples]).to(dev)
        hm = torch.from_numpy(np.stack([s[1] for s in samples])).to(dev)
        wt = torch.from_numpy(np.stack([s[2] for s in samples])).to(dev)
        with torch.autocast(dev.type, dtype=torch.float16, enabled=dev.type == "cuda"):
            p_hm, p_off = model(x)
        l_hm = focal_loss(p_hm, hm, wt)
        # offset L1 at labelled centre cells only
        l_off, n = torch.zeros((), device=dev), 0
        for b, s in enumerate(samples):
            if len(s[3]):
                r, c = torch.from_numpy(s[3][:, 0]).to(dev), torch.from_numpy(s[3][:, 1]).to(dev)
                l_off = l_off + torch.abs(p_off[b, :, r, c].float().T - torch.from_numpy(s[4]).to(dev)).sum()
                n += len(s[3])
        loss = l_hm + l_off / max(n, 1)
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        sched.step()
        if it % 200 == 0 or it == iters - 1:
            rec = {
                "iter": it,
                "loss": round(loss.item(), 4),
                "hm": round(l_hm.item(), 4),
                "s": round(time.perf_counter() - t0, 1),
            }
            log.append(rec)
            print(json.dumps(rec), flush=True)
    out = work / "models"
    out.mkdir(exist_ok=True)
    path = out / f"holdout_{holdout}.pt"
    torch.save({"model": model.state_dict(), "trained_on": clips, "iters": iters, "seed": seed}, path)
    meta = {
        "holdout": holdout,
        "trained_on": clips,
        "iters": iters,
        "batch": batch,
        "lr": lr,
        "seed": seed,
        "train_s": round(time.perf_counter() - t0, 1),
        "peak_vram_mb": int(torch.cuda.max_memory_allocated() / 2**20) if dev.type == "cuda" else None,
        "log": log,
    }
    (out / f"holdout_{holdout}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--holdout", required=True, help="clip to leave out (Del2, Del4, NDA) or 'none'")
    ap.add_argument("--iters", type=int, default=2500)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)
    if args.holdout not in (*CLIPS, "none"):
        ap.error(f"--holdout must be one of {list(CLIPS)} or none")
    print(train(args.holdout, args.iters, args.batch, seed=args.seed))


if __name__ == "__main__":
    main()
