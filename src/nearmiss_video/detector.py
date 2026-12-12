"""Centre-point vehicle detector for nadir drone video (CenterNet-style, re-implemented).

A ResNet-18 encoder and a U-Net-style decoder to stride 2 predict, per class, a heatmap whose peaks
are vehicle centres, plus a sub-pixel offset. No boxes: the engine uses class-default footprints,
so centre and class are all that matter, and at a fixed altitude a class has a nearly fixed size.
"""

from __future__ import annotations

import numpy as np

from nearmiss_video.labels import CLASSES

STRIDE = 2
# Gaussian radius of the target per class, in metres (about a third of the vehicle's width)
SIGMA_M = {
    "two_wheeler": 0.3,
    "bicycle": 0.3,
    "pedestrian": 0.3,
    "three_wheeler": 0.4,
    "car": 0.5,
    "medium": 0.6,
    "heavy": 0.9,
    "bus": 0.9,
}


def _torch():
    import torch  # noqa: PLC0415

    return torch


def build_model(pretrained: bool = True):
    torch = _torch()
    import torchvision  # noqa: PLC0415
    from torch import nn  # noqa: PLC0415

    class Up(nn.Module):
        def __init__(self, cin, cskip, cout):
            super().__init__()
            self.conv = nn.Sequential(
                nn.Conv2d(cin + cskip, cout, 3, padding=1, bias=False),
                nn.BatchNorm2d(cout),
                nn.ReLU(inplace=True),
                nn.Conv2d(cout, cout, 3, padding=1, bias=False),
                nn.BatchNorm2d(cout),
                nn.ReLU(inplace=True),
            )

        def forward(self, x, skip):
            x = nn.functional.interpolate(x, size=skip.shape[-2:], mode="bilinear", align_corners=False)
            return self.conv(torch.cat([x, skip], 1))

    class CenterNet(nn.Module):
        def __init__(self, n_classes: int):
            super().__init__()
            w = torchvision.models.ResNet18_Weights.IMAGENET1K_V1 if pretrained else None
            r = torchvision.models.resnet18(weights=w)
            self.stem = nn.Sequential(r.conv1, r.bn1, r.relu)  # s2, 64
            self.pool = r.maxpool
            self.l1, self.l2, self.l3, self.l4 = r.layer1, r.layer2, r.layer3, r.layer4  # s4..s32
            self.u3 = Up(512, 256, 256)
            self.u2 = Up(256, 128, 128)
            self.u1 = Up(128, 64, 64)
            self.u0 = Up(64, 64, 64)
            self.hm = nn.Sequential(nn.Conv2d(64, 64, 3, padding=1), nn.ReLU(inplace=True), nn.Conv2d(64, n_classes, 1))
            self.off = nn.Sequential(nn.Conv2d(64, 64, 3, padding=1), nn.ReLU(inplace=True), nn.Conv2d(64, 2, 1))
            self.hm[-1].bias.data.fill_(-2.19)  # prior 0.1, as in CenterNet

        def forward(self, x):
            s2 = self.stem(x)
            s4 = self.l1(self.pool(s2))
            s8 = self.l2(s4)
            s16 = self.l3(s8)
            s32 = self.l4(s16)
            y = self.u0(self.u1(self.u2(self.u3(s32, s16), s8), s4), s2)
            return self.hm(y), self.off(y)

    return CenterNet(len(CLASSES))


MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def to_tensor(bgr: np.ndarray):
    """HxWx3 uint8 BGR -> 1x3xHxW float tensor, ImageNet-normalised, padded to a multiple of 32."""
    torch = _torch()
    h, w = bgr.shape[:2]
    ph, pw = (-h) % 32, (-w) % 32
    rgb = bgr[:, :, ::-1].astype(np.float32) / 255.0
    rgb = (rgb - MEAN) / STD
    if ph or pw:
        rgb = np.pad(rgb, ((0, ph), (0, pw), (0, 0)))
    return torch.from_numpy(np.ascontiguousarray(rgb.transpose(2, 0, 1)))[None]


def make_targets(
    xy: np.ndarray, cls: np.ndarray, hw: tuple[int, int], px_per_m: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Heatmap (C, H/2, W/2), centre cells (n, 2 int: row, col) and offsets (n, 2) for an image of size hw."""
    H, W = hw[0] // STRIDE, hw[1] // STRIDE
    hm = np.zeros((len(CLASSES), H, W), np.float32)
    cells, offs = [], []
    yy, xx = np.mgrid[0:H, 0:W]
    for (x, y), c in zip(xy, cls, strict=True):
        cx, cy = x / STRIDE, y / STRIDE
        ix, iy = int(np.floor(cx)), int(np.floor(cy))
        if not (0 <= ix < W and 0 <= iy < H):
            continue
        s = max(SIGMA_M[CLASSES[int(c)]] * px_per_m / STRIDE, 0.8)
        r = int(np.ceil(3 * s))
        y0, y1, x0, x1 = max(iy - r, 0), min(iy + r + 1, H), max(ix - r, 0), min(ix + r + 1, W)
        g = np.exp(-((xx[y0:y1, x0:x1] - ix) ** 2 + (yy[y0:y1, x0:x1] - iy) ** 2) / (2 * s * s))
        np.maximum(hm[int(c), y0:y1, x0:x1], g, out=hm[int(c), y0:y1, x0:x1])
        cells.append((iy, ix))
        offs.append((cx - ix, cy - iy))
    return hm, np.array(cells, int).reshape(-1, 2), np.array(offs, np.float32).reshape(-1, 2)


def focal_loss(pred_logits, gt, weight):
    """CenterNet penalty-reduced focal loss; `weight` (B,1,H,W) zeroes ignored pixels."""
    torch = _torch()
    p = torch.sigmoid(pred_logits.float()).clamp(1e-4, 1 - 1e-4)
    pos = gt.eq(1).float()
    neg = 1 - pos
    pos_l = torch.log(p) * (1 - p) ** 2 * pos
    neg_l = torch.log(1 - p) * p**2 * (1 - gt) ** 4 * neg
    n_pos = (pos * weight).sum().clamp(min=1)
    return -((pos_l + neg_l) * weight).sum() / n_pos


def decode(hm_logits, off, threshold: float = 0.3, max_det: int = 1000):
    """Peaks of the heatmaps (3x3 max-pool NMS) -> rows (x_px, y_px, class, score), image pixels.

    Peaks of different classes at the same place are reduced to the highest-scoring class.
    """
    torch = _torch()
    hm = torch.sigmoid(hm_logits.float())
    best, cls = hm.max(1, keepdim=True)  # class-agnostic NMS: one vehicle per location
    keep = (best == torch.nn.functional.max_pool2d(best, 3, 1, 1)) & (best >= threshold)
    b, _, ys, xs = torch.nonzero(keep, as_tuple=True)
    scores = best[b, 0, ys, xs]
    if len(scores) > max_det:
        top = scores.topk(max_det).indices
        b, ys, xs, scores = b[top], ys[top], xs[top], scores[top]
    ox = off[b, 0, ys, xs].float()
    oy = off[b, 1, ys, xs].float()
    x = (xs.float() + ox) * STRIDE
    y = (ys.float() + oy) * STRIDE
    out = torch.stack([x, y, cls[b, 0, ys, xs].float(), scores], 1)
    return out.cpu().numpy()


class Detector:
    """Inference wrapper: whole 1080p frame at once (fits a 4 GB GPU in half precision)."""

    def __init__(self, weights: str | None, device: str = "cuda", half: bool = True, threshold: float = 0.3):
        torch = _torch()
        self.device = torch.device(device if (device != "cuda" or torch.cuda.is_available()) else "cpu")
        self.half = half and self.device.type == "cuda"
        self.model = build_model(pretrained=weights is None)
        if weights:
            state = torch.load(weights, map_location="cpu", weights_only=True)
            self.model.load_state_dict(state["model"] if "model" in state else state)
        self.model.to(self.device).eval()
        if self.half:
            self.model.half()
        if self.device.type == "cuda":
            torch.backends.cudnn.benchmark = True  # one frame size per video: tune the kernels once
        dt = torch.float16 if self.half else torch.float32
        self._mean = torch.tensor(MEAN, dtype=dt, device=self.device).view(1, 3, 1, 1)
        self._std = torch.tensor(STD, dtype=dt, device=self.device).view(1, 3, 1, 1)
        self.threshold = threshold

    def prepare(self, bgr_frames: list[np.ndarray]):
        """Same result as to_tensor, but the uint8 frames are uploaded and normalised on the device."""
        torch = _torch()
        h, w = bgr_frames[0].shape[:2]
        x = torch.from_numpy(np.stack(bgr_frames)).to(self.device)  # B,H,W,3 uint8 BGR
        x = x.flip(-1).permute(0, 3, 1, 2).to(self._mean.dtype).div_(255.0)
        x = (x - self._mean) / self._std
        return torch.nn.functional.pad(x, (0, (-w) % 32, 0, (-h) % 32))

    def __call__(self, bgr_frames: list[np.ndarray]) -> list[np.ndarray]:
        torch = _torch()
        with torch.inference_mode():
            hm, off = self.model(self.prepare(bgr_frames))
        res = []
        for i, f in enumerate(bgr_frames):
            d = decode(hm[i : i + 1], off[i : i + 1], self.threshold)
            h, w = f.shape[:2]
            res.append(d[(d[:, 0] < w) & (d[:, 1] < h)])
        return res
