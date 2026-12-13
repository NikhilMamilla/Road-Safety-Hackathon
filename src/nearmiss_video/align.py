"""Find which part of a trajectory CSV a clip shows, and the pixel -> metre transform.

Two unknowns tie a video to a published trajectory file: the time offset (the clips are short
excerpts of 41-67 minute recordings) and the similarity transform from stabilised pixels to the
file's local metres. Both are found from the data:

1. Coarse search (`xt_search`): every moving vehicle draws a streak in a time-space (x-t) image.
   The video's x-t image (moving blobs, for a candidate scale and x-flip) is cross-correlated
   against the whole recording's x-t image with an FFT. The peak gives the time offset and the
   along-road offset together; the streak slopes (speeds) only line up at the right scale.
2. Translation vote (`vote_search`): around the coarse peak, for each candidate time, scale and
   reflection, every (video point, CSV position) pair at the same instant votes for a translation;
   the placement explained by the most points wins.
3. Refinement (`refine_similarity`, `refine_joint`): video points are matched to CSV positions at the
   same instant and the similarity (with a radial lens term, see `Similarity`) is re-fitted robustly
   (iteratively reweighted, Umeyama). Time offset candidates are compared by `truncated_cost`, which
   charges unmatched points too.

Pure numpy/scipy: no OpenCV or PyTorch, so it is testable on synthetic data.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace

import numpy as np
import pandas as pd
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree

# ---------------------------------------------------------------------------------------- transform

IMAGE_TERMS = ("k1", "p1", "p2", "aspect", "cx", "cy", "r_norm")


@dataclass
class Similarity:
    """p_m = s * R(theta) * diag(1, r) * undistort(p_px) + t, with r = +1 (proper) or -1 (reflection).

    Pixel y grows downwards while most local metric frames have y upwards, so a reflection is the
    usual case for a nadir view. `scale` is metres per pixel.

    Image-space terms, applied to pixels before the similarity, in coordinates u = (p - c) / r_norm
    about (cx, cy) with r_norm the half diagonal of a 1920 x 1080 frame:
    - `k1`: one-term radial lens model, u <- u * (1 + k1 |u|^2);
    - `aspect`: a different scale across (y) than along (x) the frame, applied first,
      u_y <- u_y * (1 + aspect). Fitted per clip it came out at +0.10 (Del2), +0.06 (NDA) and -0.20
      (Del4), so it is an empirical correction (screen recording, the reference's own lateral scale),
      not one physical stretch;
    - `p1`, `p2`: perspective of a camera tilted slightly off vertical, u <- u / (1 + p1 u_x + p2 u_y).
    Together with the similarity this is a homography (without shear) plus radial distortion. The published
    trajectories were extracted from corrected frames, the clips are raw: on Del4 a plain similarity
    left errors of up to about 10 m at the frame edges and lateral errors of up to about 1.5 m on Del2.
    All zero is the plain similarity.
    """

    scale: float
    theta: float
    tx: float
    ty: float
    reflect: bool = False
    k1: float = 0.0
    p1: float = 0.0
    p2: float = 0.0
    aspect: float = 0.0
    cx: float = 960.0
    cy: float = 540.0
    r_norm: float = 1101.45

    @property
    def matrix(self) -> np.ndarray:
        c, s = np.cos(self.theta), np.sin(self.theta)
        r = -1.0 if self.reflect else 1.0
        return self.scale * np.array([[c, -s * r], [s, c * r]])

    @property
    def has_image_terms(self) -> bool:
        return bool(self.k1 or self.p1 or self.p2 or self.aspect)

    def undistort(self, px: np.ndarray) -> np.ndarray:
        """Raw pixels -> lens- and tilt-corrected pixels (the space the similarity acts on)."""
        px = np.asarray(px, float).reshape(-1, 2)
        if not self.has_image_terms:
            return px
        c = np.array([self.cx, self.cy])
        u = (px - c) / self.r_norm
        if self.aspect:
            u = u * np.array([1.0, 1.0 + self.aspect])
        if self.k1:
            u = u * (1.0 + self.k1 * (u**2).sum(1, keepdims=True))
        if self.p1 or self.p2:
            u = u / (1.0 + self.p1 * u[:, :1] + self.p2 * u[:, 1:])
        return c + u * self.r_norm

    def distort(self, px_u: np.ndarray) -> np.ndarray:
        """Inverse of `undistort` (perspective in closed form; lens by fixed-point iteration)."""
        px_u = np.asarray(px_u, float).reshape(-1, 2)
        if not self.has_image_terms:
            return px_u
        c = np.array([self.cx, self.cy])
        v = (px_u - c) / self.r_norm
        if self.p1 or self.p2:
            v = v / (1.0 - self.p1 * v[:, :1] - self.p2 * v[:, 1:])
        if self.k1:
            u = v.copy()
            for _ in range(30):
                u = v / (1.0 + self.k1 * (u**2).sum(1, keepdims=True))
            v = u
        if self.aspect:
            v = v / np.array([1.0, 1.0 + self.aspect])
        return c + v * self.r_norm

    def to_m(self, px: np.ndarray) -> np.ndarray:
        return self.undistort(px) @ self.matrix.T + np.array([self.tx, self.ty])

    def to_px(self, m: np.ndarray) -> np.ndarray:
        m = np.asarray(m, float).reshape(-1, 2)
        return self.distort((m - np.array([self.tx, self.ty])) @ np.linalg.inv(self.matrix).T)

    def with_lens(self, other: Similarity) -> Similarity:
        """This similarity with `other`'s image-space (lens and tilt) terms."""
        terms = {k: getattr(other, k) for k in IMAGE_TERMS}
        return replace(self, **terms)

    @property
    def px_per_m(self) -> float:
        """Pixels per metre at the lens centre (the scale changes slightly towards the edges when k1 != 0)."""
        return 1.0 / self.scale

    def as_dict(self) -> dict:
        d = asdict(self)
        d["px_per_m"] = self.px_per_m
        d["theta_deg"] = float(np.degrees(self.theta))
        return d


def fit_similarity(src: np.ndarray, dst: np.ndarray, reflect: bool, w: np.ndarray | None = None) -> Similarity:
    """Weighted least-squares similarity src(px) -> dst(m) (Umeyama), with or without reflection."""
    src, dst = np.asarray(src, float), np.asarray(dst, float)
    w = np.ones(len(src)) if w is None else np.asarray(w, float)
    w = w / w.sum()
    s_in = src.copy()
    if reflect:
        s_in[:, 1] = -s_in[:, 1]
    mu_s, mu_d = w @ s_in, w @ dst
    a, b = s_in - mu_s, dst - mu_d
    cov = (b * w[:, None]).T @ a
    u, sv, vt = np.linalg.svd(cov)
    d = np.sign(np.linalg.det(u @ vt))
    D = np.diag([1.0, d])
    R = u @ D @ vt
    var = (w * (a**2).sum(1)).sum()
    scale = float(np.trace(np.diag(sv) @ D) / var)
    t = mu_d - scale * R @ mu_s
    theta = float(np.arctan2(R[1, 0], R[0, 0]))
    return Similarity(scale, theta, float(t[0]), float(t[1]), reflect)


# --------------------------------------------------------------------------------- ground truth


def gt_at(gt: pd.DataFrame, t: float) -> pd.DataFrame:
    """Rows of a tidy 0.1 s table at time t, linearly interpolated between grid points."""
    k0 = np.floor(t / 0.1 + 1e-9) * 0.1
    a = gt[np.isclose(gt["t"], round(k0, 1))]
    b = gt[np.isclose(gt["t"], round(k0 + 0.1, 1))]
    f = (t - k0) / 0.1
    m = a.merge(b[["track_id", "x", "y"]], on="track_id", how="inner", suffixes=("", "_b"))
    m["x"] = m["x"] + f * (m["x_b"] - m["x"])
    m["y"] = m["y"] + f * (m["y_b"] - m["y"])
    return m.drop(columns=["x_b", "y_b"])


class GtIndex:
    """Fast lookup of positions at any time from a tidy table (0.1 s grid)."""

    def __init__(self, gt: pd.DataFrame):
        g = gt.sort_values(["t", "track_id"]).reset_index(drop=True)
        self.k = np.round(g["t"].to_numpy() / 0.1).astype(np.int64)
        self.xy = g[["x", "y"]].to_numpy(float)
        self.tid = g["track_id"].to_numpy()
        self.vtype = g["vtype"].to_numpy(object)
        self.speed = g["speed_ms"].to_numpy(float) if "speed_ms" in g else np.zeros(len(g))
        self.kmin, self.kmax = int(self.k.min()), int(self.k.max())
        self.start = np.searchsorted(self.k, np.arange(self.kmin, self.kmax + 2))

    def _slice(self, k: int) -> slice:
        if k < self.kmin or k > self.kmax:
            return slice(0, 0)
        return slice(self.start[k - self.kmin], self.start[k - self.kmin + 1])

    def at(self, t: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(track_id, xy, vtype, speed) at time t, interpolated between the two nearest grid steps."""
        k0 = int(np.floor(t / 0.1 + 1e-9))
        f = t / 0.1 - k0
        s0, s1 = self._slice(k0), self._slice(k0 + 1)
        id0, id1 = self.tid[s0], self.tid[s1]
        common, i0, i1 = np.intersect1d(id0, id1, assume_unique=True, return_indices=True)
        xy = self.xy[s0][i0] * (1 - f) + self.xy[s1][i1] * f
        sp = self.speed[s0][i0] * (1 - f) + self.speed[s1][i1] * f
        return common, xy, self.vtype[s0][i0], sp


# ------------------------------------------------------------------------------- coarse search


def blob_direction(blobs: np.ndarray, k: int = 2, max_px: float = 15.0) -> np.ndarray:
    """dx (px) of each blob to its mutual nearest blob k frames later (NaN if none).

    blobs: rows (frame, t, x, y, ...). Used only to split traffic by direction of travel.
    """
    frame = blobs[:, 0].astype(int)
    out = np.full(len(blobs), np.nan)
    order = np.argsort(frame, kind="stable")
    frames = np.unique(frame)
    by = {f: order[np.searchsorted(frame[order], f) : np.searchsorted(frame[order], f, side="right")] for f in frames}
    for f in frames:
        a, b = by[f], by.get(f + k)
        if b is None or len(a) == 0 or len(b) == 0:
            continue
        ta, tb = cKDTree(blobs[a, 2:4]), cKDTree(blobs[b, 2:4])
        da, ia = tb.query(blobs[a, 2:4], distance_upper_bound=max_px)
        _, ib = ta.query(blobs[b, 2:4], distance_upper_bound=max_px)
        ok = np.isfinite(da)
        ok[ok] &= ib[ia[ok]] == np.arange(len(a))[ok]
        out[a[ok]] = blobs[b[ia[ok]], 2] - blobs[a[ok], 2]
    return out


def _xt_image(t: np.ndarray, x: np.ndarray, t0: float, nt: int, x0: float, nx: int, dt: float, dx: float, w=None):
    it = np.floor((t - t0) / dt).astype(np.int64)
    ix = np.floor((x - x0) / dx).astype(np.int64)
    ok = (it >= 0) & (it < nt) & (ix >= 0) & (ix < nx)
    img = np.zeros((nt, nx))
    np.add.at(img, (it[ok], ix[ok]), 1.0 if w is None else w[ok])
    return img


def _blur(img: np.ndarray, sigma: float = 1.0) -> np.ndarray:
    from scipy.ndimage import gaussian_filter  # noqa: PLC0415

    return gaussian_filter(img, sigma)


@dataclass
class CoarseHit:
    score: float
    second: float  # best score at least `exclusion_s` away in time
    px_per_m: float
    flip_x: int  # +1: metres grow with pixel x; -1: they decrease
    direction: int  # which video traffic direction matched: +1 moving to +px x, -1 to -px x
    t_offset: float  # CSV time = video time + t_offset
    x_offset: float  # CSV x = flip_x * px / px_per_m + x_offset

    def as_dict(self) -> dict:
        return asdict(self)


def xt_search(
    blobs: np.ndarray,
    dirs: np.ndarray,
    gt: pd.DataFrame,
    px_per_m_grid: np.ndarray,
    dt: float = 0.2,
    dx: float = 1.0,
    exclusion_s: float = 5.0,
    min_speed_ms: float = 1.0,
) -> list[CoarseHit]:
    """Grid search over scale, x-flip and traffic direction; FFT correlation over (time, x) offsets.

    Returns hits sorted by normalised correlation (best first), one per (scale, flip, direction).
    Only moving CSV rows (speed > min_speed_ms) enter, to match the moving-blob detector.
    """
    g = gt[gt["speed_ms"] > min_speed_ms]
    g = g[np.isclose((g["t"] / dt) - np.round(g["t"] / dt), 0, atol=1e-6)]
    cx0 = float(g["x"].min()) - 5
    cnx = int(np.ceil((g["x"].max() + 5 - cx0) / dx))
    ct0 = float(g["t"].min())
    cnt = int(np.ceil((g["t"].max() - ct0) / dt)) + 1
    C = _blur(_xt_image(g["t"].to_numpy(), g["x"].to_numpy(), ct0, cnt, cx0, cnx, dt, dx))
    C2 = C**2
    local = {}  # window sums of C and C^2 per video-image shape (Pearson normalisation)

    vt = blobs[:, 1]
    vt0 = float(vt.min())
    vnt = int(np.ceil((vt.max() - vt0) / dt)) + 1
    frames_per_bin = np.bincount(np.floor((np.unique(vt) - vt0) / dt).astype(int), minlength=vnt).clip(min=1)
    hits = []
    for direction in (+1, -1):
        sel = np.isfinite(dirs) & (np.sign(dirs) == direction) & (np.abs(dirs) > 0.5)
        if sel.sum() < 20:
            continue
        for ppm in px_per_m_grid:
            for flip in (+1, -1):
                xm = flip * blobs[sel, 2] / ppm
                vx0 = float(xm.min())
                vnx = int(np.ceil((xm.max() - vx0) / dx)) + 1
                V = _xt_image(vt[sel], xm, vt0, vnt, vx0, vnx, dt, dx)
                V = _blur(V / frames_per_bin[:, None])
                V = V - V.mean()
                nv = np.linalg.norm(V)
                if nv == 0 or vnx >= cnx + vnx - 1:
                    continue
                num = fftconvolve(C, V[::-1, ::-1], mode="full")  # V is zero-mean: mean of C cancels
                if V.shape not in local:
                    ones = np.ones_like(V)
                    s1 = fftconvolve(C, ones, mode="full")
                    s2 = fftconvolve(C2, ones, mode="full")
                    # variance of the CSV window, not its energy: in dense traffic the x-t image is
                    # filled almost everywhere, and an energy normaliser makes every placement look alike
                    local[V.shape] = np.sqrt(np.clip(s2 - s1**2 / V.size, 1e-9, None))
                ncc = num / (local[V.shape] * nv)
                # only placements where the video window lies inside the recording in time
                ncc[: vnt - 1, :] = -np.inf
                ncc[cnt:, :] = -np.inf
                i, j = np.unravel_index(np.argmax(ncc), ncc.shape)
                best = float(ncc[i, j])
                ex = int(exclusion_s / dt)
                rest = ncc.copy()
                rest[max(i - ex, 0) : i + ex + 1, :] = -np.inf
                second = float(rest.max())
                t_off = ct0 + (i - (vnt - 1)) * dt - vt0
                x_off = cx0 + (j - (vnx - 1)) * dx - vx0
                hits.append(CoarseHit(best, second, float(ppm), flip, direction, float(t_off), float(x_off)))
    return sorted(hits, key=lambda h: -h.score)


# ----------------------------------------------------------------------------------- refinement


@dataclass
class Alignment:
    sim: Similarity
    t_offset: float  # CSV time = rate * video time + t_offset
    rate: float
    rmse_m: float  # matched residual after the fit (moving vehicles)
    median_m: float
    n_pairs: int
    n_frames: int

    def csv_time(self, t_video):
        return self.rate * np.asarray(t_video, float) + self.t_offset

    def as_dict(self) -> dict:
        return {
            "similarity": self.sim.as_dict(),
            "t_offset_s": self.t_offset,
            "rate": self.rate,
            "rmse_m": self.rmse_m,
            "median_m": self.median_m,
            "n_pairs": self.n_pairs,
            "n_frames": self.n_frames,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Alignment:
        s = d["similarity"]
        lens = {k: s[k] for k in IMAGE_TERMS if k in s}  # files from before these terms: none
        sim = Similarity(s["scale"], s["theta"], s["tx"], s["ty"], s["reflect"], **lens)
        return cls(sim, d["t_offset_s"], d["rate"], d["rmse_m"], d["median_m"], d["n_pairs"], d["n_frames"])


def _pairs(points_by_frame, gti: GtIndex, sim: Similarity, t_offset: float, rate: float, gate_m: float):
    src, dst, frames_used = [], [], 0
    for t, px in points_by_frame:
        _, xy, _, _ = gti.at(rate * t + t_offset)
        if len(xy) == 0 or len(px) == 0:
            continue
        pm = sim.to_m(px)
        d, j = cKDTree(xy).query(pm, distance_upper_bound=gate_m)
        ok = np.isfinite(d)
        if not ok.any():
            continue
        # mutual nearest neighbours only
        d2, i2 = cKDTree(pm).query(xy[j[ok]])
        mutual = i2 == np.flatnonzero(ok)
        src.append(px[ok][mutual])
        dst.append(xy[j[ok]][mutual])
        frames_used += 1
    if not src:
        return np.zeros((0, 2)), np.zeros((0, 2)), 0
    return np.vstack(src), np.vstack(dst), frames_used


def residual(points_by_frame, gti: GtIndex, sim: Similarity, t_offset: float, rate: float, gate_m: float):
    src, dst, nf = _pairs(points_by_frame, gti, sim, t_offset, rate, gate_m)
    if len(src) == 0:
        return np.inf, 0, nf
    r = np.hypot(*(sim.to_m(src) - dst).T)
    return float(np.median(r)), len(src), nf


def truncated_cost(points_by_frame, gti: GtIndex, sim: Similarity, t_offset: float, rate: float, gate_m: float):
    """Mean over all video points of min(distance to the nearest reference position, gate).

    Unlike the median of matched pairs, every point counts: a placement that explains a few vehicles
    very well and leaves the rest unmatched pays the full gate for each of the rest. Selecting the time
    offset by the matched median let Del4 settle where about 2 vehicles per frame matched.
    """
    tot, n = 0.0, 0
    for t, px in points_by_frame:
        if len(px) == 0:
            continue
        n += len(px)
        _, xy, _, _ = gti.at(rate * t + t_offset)
        if len(xy) == 0:
            tot += gate_m * len(px)
            continue
        d, _ = cKDTree(xy).query(sim.to_m(px), distance_upper_bound=gate_m)
        tot += float(np.minimum(d, gate_m).sum())
    return tot / n if n else np.inf


def reference_coverage(
    points_by_frame,
    gti: GtIndex,
    sim: Similarity,
    t_offset: float,
    rate: float = 1.0,
    gate_m: float = 1.0,
    shape: tuple[int, int] = (1080, 1920),
    margin_px: int = 20,
) -> float:
    """Share of reference vehicles inside the image that have a video point within `gate_m`.

    A sanity check independent of how the fit was chosen: correct sample-clip alignments reach about
    half (the rest are vehicles the moving-blob detector misses: dark, queued or under trees); the
    wrong first Del4 fit reached 13 %.
    """
    hit = tot = 0
    for t, px in points_by_frame:
        _, xy, _, _ = gti.at(rate * t + t_offset)
        if len(xy) == 0:
            continue
        p = sim.to_px(xy)
        inside = (p[:, 0] > margin_px) & (p[:, 0] < shape[1] - margin_px)
        inside &= (p[:, 1] > margin_px) & (p[:, 1] < shape[0] - margin_px)
        xy = xy[inside]
        tot += len(xy)
        if len(xy) and len(px):
            d, _ = cKDTree(sim.to_m(px)).query(xy)
            hit += int((d <= gate_m).sum())
    return hit / tot if tot else 0.0


_KEY = 2**21  # sparse 2-D bin keys: (ix + 2^20) * 2^21 + (iy + 2^20)


def translation_vote(
    points_by_frame,
    gti: GtIndex,
    sim0: Similarity,
    t_offset: float,
    rate: float = 1.0,
    bin_m: float = 0.5,
    reach_m: float = 1000.0,
) -> tuple[float, tuple[float, float]]:
    """Best single translation for a given scale/rotation/time: (share of video points it explains, (tx, ty)).

    Every (video point, reference position) pair at the same instant votes for the translation that
    would superimpose them; the true translation collects a vote from every correctly placed point.
    A vote counts within one bin either side (about 0.75 m at 0.5 m bins).
    """
    offs, n = [], 0
    for t, px in points_by_frame:
        n += len(px)
        _, xy, _, _ = gti.at(rate * t + t_offset)
        if len(xy) and len(px):
            offs.append((xy[None, :, :] - sim0.to_m(px)[:, None, :]).reshape(-1, 2))
    if not offs:
        return 0.0, (0.0, 0.0)
    o = np.vstack(offs)
    o = o[(np.abs(o) < reach_m).all(axis=1)]
    ij = np.floor(o / bin_m).astype(np.int64) + _KEY // 2
    u, c = np.unique(ij[:, 0] * _KEY + ij[:, 1], return_counts=True)
    total = c.astype(float)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx or dy:
                nk = u + dx * _KEY + dy
                k = np.searchsorted(u, nk).clip(0, len(u) - 1)
                hit = u[k] == nk
                total[hit] += c[k[hit]]
    b = int(np.argmax(total))
    ix, iy = u[b] // _KEY - _KEY // 2, u[b] % _KEY - _KEY // 2
    return float(total[b] / max(n, 1)), ((ix + 0.5) * bin_m, (iy + 0.5) * bin_m)


@dataclass
class VoteHit:
    share: float
    t_offset: float
    sim: Similarity


def vote_search(
    points_by_frame,
    gti: GtIndex,
    t_center: float,
    px_per_m: float,
    theta: float,
    reflects=(False, True),
    t_span: float = 6.0,
    scale_span: float = 0.15,
    coarse=(0.2, 0.2),
    fine=(0.05, 0.05),
) -> list[VoteHit]:
    """Time offset, scale and reflection by translation voting, coarse grid then fine around the best.

    Returns hits sorted by share (best first); the coarse grid is kept in the list so that the best
    placement more than a second away (the ambiguity check) can be read from it.
    """
    hits = []

    def evaluate(t, ppm, reflect):
        s0 = Similarity(1.0 / ppm, theta, 0.0, 0.0, reflect)
        share, (tx, ty) = translation_vote(points_by_frame, gti, s0, t)
        hits.append(VoteHit(share, float(t), Similarity(1.0 / ppm, theta, tx, ty, reflect)))

    # scales on fixed multiples of the step, so that searches for two files of one image share values
    lo, hi = px_per_m * (1 - scale_span), px_per_m * (1 + scale_span)
    scales = coarse[1] * np.arange(np.ceil(lo / coarse[1] - 1e-9), np.floor(hi / coarse[1] + 1e-9) + 1)
    for reflect in reflects:
        for ppm in scales:
            for t in np.arange(t_center - t_span, t_center + t_span + 1e-9, coarse[0]):
                evaluate(t, ppm, reflect)
    best = max(hits, key=lambda h: h.share)
    for ppm in np.arange(best.sim.px_per_m - coarse[1], best.sim.px_per_m + coarse[1] + 1e-9, fine[1]):
        for t in np.arange(best.t_offset - coarse[0], best.t_offset + coarse[0] + 1e-9, fine[0]):
            evaluate(t, ppm, best.sim.reflect)
    return sorted(hits, key=lambda h: -h.share)


def refine_similarity(
    points_by_frame: list[tuple[float, np.ndarray]],
    gti: GtIndex,
    init: Similarity,
    t_offset: float,
    rate: float = 1.0,
    gates_m=(6.0, 4.0, 3.0, 2.0, 1.5),
    iters_per_gate: int = 3,
) -> tuple[Similarity, np.ndarray, np.ndarray]:
    """Alternate mutual-NN matching and a Huber-weighted similarity fit, shrinking the gate."""
    sim = init
    src = dst = np.zeros((0, 2))
    for gate in gates_m:
        for _ in range(iters_per_gate):
            src, dst, _ = _pairs(points_by_frame, gti, sim, t_offset, rate, gate)
            if len(src) < 10:
                break
            r = np.hypot(*(sim.to_m(src) - dst).T)
            c = max(np.median(r) * 1.5, 0.3)
            w = np.where(r <= c, 1.0, c / np.maximum(r, 1e-9))
            # the fit is linear in undistorted pixels; the lens term is kept as it is
            sim = fit_similarity(sim.undistort(src), dst, sim.reflect, w).with_lens(sim)
    return sim, src, dst


FITTED_IMAGE_TERMS = ("k1", "p1", "p2", "aspect")


def fit_image_terms(
    fits: dict,
    gates_m=(6.0, 4.0, 3.0, 2.0, 1.5, 1.0),
    iters_per_gate: int = 2,
    frame_step: int = 2,
    bound: float = 0.3,
) -> tuple[dict[str, Similarity], dict]:
    """Lens, tilt and display stretch shared by all files of one clip; each file keeps its similarity.

    `fits`: name -> (points_by_frame, GtIndex, Alignment) with each file's time offset already found.
    All files of a clip are seen through one camera at one attitude and recorded through one screen, so
    the image-space terms (FITTED_IMAGE_TERMS) are common, and the files' different parts of the frame
    constrain them together. Robust least squares (Huber) over mutual-nearest-neighbour pairs,
    re-paired at each gate. Returns the new similarities and a record of the fit.
    """
    from scipy.optimize import least_squares  # noqa: PLC0415

    names = list(fits)
    m = len(FITTED_IMAGE_TERMS)
    first = fits[names[0]][2].sim
    img = np.array([getattr(first, k) for k in FITTED_IMAGE_TERMS], float)
    sims = {s: fits[s][2].sim for s in names}
    history = []

    def terms(v) -> dict:
        return {k: float(v[j]) for j, k in enumerate(FITTED_IMAGE_TERMS)}

    def build(x, i, s):
        ls, th, tx, ty = x[m + 4 * i : m + 4 + 4 * i]
        return replace(sims[s], scale=float(np.exp(ls)), theta=float(th), tx=float(tx), ty=float(ty), **terms(x))

    for gate in gates_m:
        for _ in range(iters_per_gate):
            pairs = {}
            for s in names:
                pbf, gti, al = fits[s]
                pairs[s] = _pairs(pbf[::frame_step], gti, replace(sims[s], **terms(img)), al.t_offset, al.rate, gate)[
                    :2
                ]
            if min(len(p[0]) for p in pairs.values()) < 30:
                continue
            x0 = np.concatenate(
                [np.clip(img, -bound, bound)]
                + [[np.log(sims[s].scale), sims[s].theta, sims[s].tx, sims[s].ty] for s in names]
            )

            def resid(x, pairs=pairs):
                return np.concatenate(
                    [(build(x, i, s).to_m(p[0]) - p[1]).ravel() for i, (s, p) in enumerate(pairs.items())]
                )

            n = len(x0)
            lb = np.r_[[-bound] * m, [-np.inf] * (n - m)]
            ub = np.r_[[bound] * m, [np.inf] * (n - m)]
            r = least_squares(resid, x0, loss="huber", f_scale=0.3, bounds=(lb, ub), x_scale="jac", max_nfev=200)
            img = r.x[:m]
            sims = {s: build(r.x, i, s) for i, s in enumerate(names)}
            res = np.hypot(*resid(r.x).reshape(-1, 2).T)
            history.append({"gate_m": gate, "pairs": int(len(res)), "median_m": float(np.median(res)), **terms(img)})
    return sims, {**terms(img), "bound": bound, "history": history}


def refine_time(
    points_by_frame,
    gti: GtIndex,
    sim: Similarity,
    t_offset: float,
    rate: float = 1.0,
    span_s: float = 0.6,
    step_s: float = 0.02,
) -> tuple[float, float]:
    """Time offset (fine grid) minimising the median matched residual; returns (t_offset, residual)."""
    best = (t_offset, np.inf)
    for dt in np.arange(-span_s, span_s + 1e-9, step_s):
        med, n, _ = residual(points_by_frame, gti, sim, t_offset + dt, rate, 2.0)
        if n >= 20 and med < best[1]:
            best = (t_offset + float(dt), med)
    return best


def refine_joint(
    points_by_frame,
    gti: GtIndex,
    sim: Similarity,
    t_offset: float,
    rate: float = 1.0,
    span_s: float = 0.6,
    steps_s=(0.05, 0.01),
    gates_m=(2.0, 1.5, 1.0),
    frame_step: int = 2,
) -> tuple[Similarity, float, float]:
    """Time offset and similarity together: refit the geometry at each candidate time.

    A time error dt is indistinguishable from a shift of (speed x dt) along the road when all
    vehicles move the same way at the same speed; fitting geometry first then searching time lands in
    a false minimum. Refitting the similarity per candidate makes the speed spread (and opposite
    traffic, when present) pin down the time. Returns (similarity, t_offset, median residual).
    """
    sub = points_by_frame[::frame_step]
    centre, half = t_offset, span_s
    best = (sim, t_offset, np.inf)
    start = sim
    for step in steps_s:
        for cand in np.arange(centre - half, centre + half + 1e-9, step):
            s2, src, _ = refine_similarity(sub, gti, start, float(cand), rate, gates_m=gates_m, iters_per_gate=2)
            # every point counts (truncated cost), not only the matched ones (see truncated_cost)
            cost = truncated_cost(sub, gti, s2, float(cand), rate, gates_m[-1])
            if len(src) >= 20 and cost < best[2]:
                best = (s2, float(cand), cost)
        centre, half, start = best[1], step * 2, best[0]
    s2, _, _ = refine_similarity(points_by_frame, gti, best[0], best[1], rate, gates_m=gates_m)
    med, _, _ = residual(points_by_frame, gti, s2, best[1], rate, gates_m[-1])
    return s2, best[1], med


def initial_similarity(hit: CoarseHit, points_by_frame, gti: GtIndex, reflect: bool) -> tuple[Similarity, float]:
    """Similarity from a coarse hit: x from the hit; y offset from a 1-D search of matched rows."""
    s = 1.0 / hit.px_per_m
    theta = 0.0 if hit.flip_x > 0 else np.pi
    # with theta = pi the x axis flips; the reflection then decides the y direction
    base = Similarity(s, theta, hit.x_offset, 0.0, reflect)
    # y offset: histogram of (gt_y - mapped_y) over x-matched pairs
    dys = []
    for t, px in points_by_frame[:: max(len(points_by_frame) // 40, 1)]:
        _, xy, _, _ = gti.at(t + hit.t_offset)
        if len(xy) == 0 or len(px) == 0:
            continue
        pm = base.to_m(px)
        for p in pm:
            near = np.abs(xy[:, 0] - p[0]) < 1.5
            dys.extend(xy[near, 1] - p[1])
    if not dys:
        return base, 0.0
    dys = np.asarray(dys)
    h, edges = np.histogram(dys, bins=np.arange(dys.min() - 1, dys.max() + 2, 0.5))
    hs = np.convolve(h, np.ones(5) / 5, mode="same")
    ty = float(edges[np.argmax(hs)] + 0.25)
    return Similarity(s, theta, hit.x_offset, ty, reflect), float(hs.max() / max(len(dys), 1))
