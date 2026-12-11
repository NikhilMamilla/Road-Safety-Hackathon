"""Oriented-rectangle footprints and distances. Vectorised over leading dimensions.

Convention: heading is radians counter-clockwise from +x; `l` runs along the heading,
`w` across it. Corner order is counter-clockwise: rear-right, front-right, front-left, rear-left.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from nearmiss.config import Footprint


def rect_corners(x, y, heading, w, l) -> np.ndarray:  # noqa: E741
    """Corners of oriented rectangles, shape (..., 4, 2). Inputs broadcast; scalars give (4, 2)."""
    x, y, h, w, l = np.broadcast_arrays(*(np.asarray(a, dtype=float) for a in (x, y, heading, w, l)))  # noqa: E741
    c, s = np.cos(h), np.sin(h)
    lon = np.stack([-l / 2, l / 2, l / 2, -l / 2], axis=-1)
    lat = np.stack([-w / 2, -w / 2, w / 2, w / 2], axis=-1)
    px = x[..., None] + lon * c[..., None] - lat * s[..., None]
    py = y[..., None] + lon * s[..., None] + lat * c[..., None]
    return np.stack([px, py], axis=-1)


def rect_distance(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Minimum distance between rectangles given as corner arrays (..., 4, 2); 0 if they touch or overlap."""
    a, b = np.broadcast_arrays(a, b)
    return np.where(_overlap(a, b), 0.0, np.minimum(_vertex_edge(a, b), _vertex_edge(b, a)))


def _vertex_edge(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Smallest distance from any vertex of p to any edge of q."""
    pts = p[..., :, None, :]  # (...,4,1,2)
    a = q[..., None, :, :]  # (...,1,4,2)
    ab = np.roll(q, -1, axis=-2)[..., None, :, :] - a
    t = np.clip(((pts - a) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-12), 0.0, 1.0)
    return np.linalg.norm(pts - (a + t[..., None] * ab), axis=-1).min(axis=(-2, -1))


def nearest_points(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Nearest points of two rectangles (corner arrays (..., 4, 2)).

    Returns (gap, pa, pb, overlap): gap is the minimum distance (0 if touching/overlapping),
    pa on A and pb on B realise it. Where `overlap` is True pa and pb are not meaningful (NaN).
    """
    a, b = np.broadcast_arrays(a, b)
    d1, va, eb = _vertex_edge_pts(a, b)  # vertex of A, closest point on B's boundary
    d2, vb, ea = _vertex_edge_pts(b, a)  # vertex of B, closest point on A's boundary
    swap = (d2 < d1)[..., None]
    pa, pb = np.where(swap, ea, va), np.where(swap, vb, eb)
    overlap = _overlap(a, b)
    gap = np.where(overlap, 0.0, np.minimum(d1, d2))
    pa, pb = np.where(overlap[..., None], np.nan, pa), np.where(overlap[..., None], np.nan, pb)
    return gap, pa, pb, overlap


def _vertex_edge_pts(p: np.ndarray, q: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Like _vertex_edge but also returns the realising vertex of p and the closest point on q's boundary."""
    pts = p[..., :, None, :]
    a = q[..., None, :, :]
    ab = np.roll(q, -1, axis=-2)[..., None, :, :] - a
    t = np.clip(((pts - a) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-12), 0.0, 1.0)
    closest = a + t[..., None] * ab  # (..., 4, 4, 2)
    d = np.linalg.norm(pts - closest, axis=-1).reshape(*p.shape[:-2], 16)
    k = d.argmin(-1)[..., None]
    dmin = np.take_along_axis(d, k, -1)[..., 0]
    vertex = np.take_along_axis(p, (k // 4)[..., None], axis=-2)[..., 0, :]
    point = np.take_along_axis(closest.reshape(*p.shape[:-2], 16, 2), k[..., None], axis=-2)[..., 0, :]
    return dmin, vertex, point


def _overlap(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Separating-axis test: True where the convex quadrilaterals touch or intersect."""
    sep = np.zeros(a.shape[:-2], dtype=bool)
    for poly in (a, b):
        for k in (0, 1):  # two edge directions are enough for a rectangle
            e = poly[..., k + 1, :] - poly[..., k, :]
            axis = np.stack([-e[..., 1], e[..., 0]], axis=-1)[..., None, :]
            pa, pb = (a * axis).sum(-1), (b * axis).sum(-1)
            sep |= (pa.max(-1) < pb.min(-1)) | (pb.max(-1) < pa.min(-1))
    return ~sep


def point_in_polygon(points: np.ndarray, polygon: np.ndarray) -> np.ndarray:
    """Even-odd ray casting. points (N, 2), polygon (M, 2) -> bool (N,). Boundary points are unspecified."""
    px, py = np.asarray(points, dtype=float).T
    vx, vy = np.asarray(polygon, dtype=float).T
    vx2, vy2 = np.roll(vx, -1), np.roll(vy, -1)
    inside = np.zeros(px.shape, dtype=bool)
    for x1, y1, x2, y2 in zip(vx, vy, vx2, vy2, strict=True):
        if y1 == y2:
            continue
        crosses = (y1 > py) != (y2 > py)
        x_at = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
        inside ^= crosses & (px < x_at)
    return inside


def resolve_footprint(w, l, vtype, fallback: dict[str, Footprint]) -> tuple[np.ndarray, np.ndarray]:  # noqa: E741
    """Keep w/l from the data; replace NaN or non-positive values with the per-class fallback."""
    w, l = np.array(w, dtype=float), np.array(l, dtype=float)  # noqa: E741
    vt = pd.Series(np.asarray(vtype, dtype=object))
    unknown = set(vt.dropna()) - set(fallback)
    if unknown:
        raise KeyError(f"no footprint fallback for vtypes {sorted(unknown)}")
    fw = vt.map(lambda v: fallback[v].w).to_numpy(dtype=float)
    fl = vt.map(lambda v: fallback[v].l).to_numpy(dtype=float)
    bad_w, bad_l = ~(w > 0), ~(l > 0)
    w[bad_w], l[bad_l] = fw[bad_w], fl[bad_l]
    return w, l
