"""Find which part of a trajectory CSV a clip shows, and the pixel -> metre transform.

Two unknowns tie a video to a published trajectory file: the time offset (the clips are short
excerpts of 41-67 minute recordings) and the similarity transform from stabilised pixels to the
file's local metres. Both are found from the data:

1. Coarse search (`xt_search`): every moving vehicle draws a streak in a time-space (x-t) image.
   The video's x-t image (moving blobs, for a candidate scale and x-flip) is cross-correlated
   against the whole recording's x-t image with an FFT. The peak gives the time offset and the
   along-road offset together; the streak slopes (speeds) only line up at the right scale.
2. Refinement (`refine_similarity`): with the time offset fixed, video points are matched to CSV
   positions at the same instant and a similarity transform (scale, rotation, translation, with an
   optional reflection) is re-fitted robustly (iteratively reweighted, Umeyama). The time offset is
   then refined on a fine grid by minimising the matched residual.

Pure numpy/scipy: no OpenCV or PyTorch, so it is testable on synthetic data.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree

# ---------------------------------------------------------------------------------------- transform


@dataclass
class Similarity:
    """p_m = s * R(theta) * diag(1, r) * p_px + t, with r = +1 (proper) or -1 (reflection).

    Pixel y grows downwards while most local metric frames have y upwards, so a reflection is the
    usual case for a nadir view. `scale` is metres per pixel.
    """

    scale: float
    theta: float
    tx: float
    ty: float
    reflect: bool = False

    @property
    def matrix(self) -> np.ndarray:
        c, s = np.cos(self.theta), np.sin(self.theta)
        r = -1.0 if self.reflect else 1.0
        return self.scale * np.array([[c, -s * r], [s, c * r]])

    def to_m(self, px: np.ndarray) -> np.ndarray:
        px = np.asarray(px, float).reshape(-1, 2)
        return px @ self.matrix.T + np.array([self.tx, self.ty])

    def to_px(self, m: np.ndarray) -> np.ndarray:
        m = np.asarray(m, float).reshape(-1, 2)
        return (m - np.array([self.tx, self.ty])) @ np.linalg.inv(self.matrix).T

    @property
    def px_per_m(self) -> float:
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
        sim = Similarity(s["scale"], s["theta"], s["tx"], s["ty"], s["reflect"])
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
            sim = fit_similarity(src, dst, sim.reflect, w)
    return sim, src, dst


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
    for step in steps_s:
        for cand in np.arange(centre - half, centre + half + 1e-9, step):
            s2, _, _ = refine_similarity(sub, gti, best[0], float(cand), rate, gates_m=gates_m, iters_per_gate=2)
            med, n, _ = residual(sub, gti, s2, float(cand), rate, gates_m[-1])
            if n >= 20 and med < best[2]:
                best = (s2, float(cand), med)
        centre, half = best[1], step * 2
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
