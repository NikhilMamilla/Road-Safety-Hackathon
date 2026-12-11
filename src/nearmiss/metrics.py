"""Surrogate safety measures for pairs of oriented-rectangle vehicles.

All functions are pure and vectorised over leading array dimensions. Units: metres, seconds,
radians (degrees where the name says so). Heading is counter-clockwise from +x. "a" and "b" are
the two vehicles of a pair; every measure except `lateral_clearance` is symmetric in a and b.

Time-to-collision (TTC) is computed EXACTLY, not by stepping. Two translating rectangles overlap
at time tau iff the vector between their centres, d0 + vrel*tau, lies inside the Minkowski sum of
the two (centrally symmetric) rectangles. That sum is a convex polygon whose edge normals are the
four rectangle axes, so the overlap interval is the intersection of four slabs (separating-axis
theorem): the first-contact time is the entry time of that ray. tests/test_metrics.py checks it
against an independent step-and-bisect oracle.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np

from nearmiss.geometry import nearest_points, rect_corners

_EPS = 1e-12


class State(NamedTuple):
    """Kinematic state of vehicles: centre (x, y), velocity (vx, vy), heading h, footprint width w, length l."""

    x: np.ndarray
    y: np.ndarray
    vx: np.ndarray
    vy: np.ndarray
    h: np.ndarray
    w: np.ndarray
    l: np.ndarray  # noqa: E741

    @classmethod
    def of(cls, x=0.0, y=0.0, vx=0.0, vy=0.0, h=0.0, w=1.0, l=1.0) -> State:  # noqa: E741
        return cls(*np.broadcast_arrays(*(np.asarray(a, dtype=float) for a in (x, y, vx, vy, h, w, l))))

    def scaled(self, factor: float) -> State:
        """Footprint scaled about its centre (sensitivity analysis); kinematics unchanged."""
        return self._replace(w=self.w * factor, l=self.l * factor)

    def corners(self) -> np.ndarray:
        return rect_corners(self.x, self.y, self.h, self.w, self.l)


def wrap_pi(angle):
    """Wrap angle(s) to [-pi, pi)."""
    return (np.asarray(angle) + np.pi) % (2 * np.pi) - np.pi


def footprint_gap(a: State, b: State) -> np.ndarray:
    """(a) Footprint gap, m: minimum distance between the two oriented rectangles; 0 if they touch or overlap."""
    return nearest_points(a.corners(), b.corners())[0]


def closing_speed_and_gap(a: State, b: State) -> tuple[np.ndarray, np.ndarray]:
    """Gap (m) and closing speed (m/s) of a pair, the inputs of DRAC.

    closing = -d(gap)/dt = (v_a - v_b) . n, with n the unit vector from the nearest point on A to the
    nearest point on B (for convex bodies translating rigidly this is the exact derivative of the gap).
    Positive = approaching. If the footprints overlap (gap 0) n is the centre-to-centre direction.
    """
    gap, pa, pb, overlap = nearest_points(a.corners(), b.corners())
    n = pb - pa
    centre = np.stack([b.x - a.x, b.y - a.y], axis=-1)
    n = np.where(overlap[..., None], centre, n)
    norm = np.linalg.norm(n, axis=-1, keepdims=True)
    n = np.divide(n, norm, out=np.zeros_like(n), where=norm > _EPS)
    closing = (a.vx - b.vx) * n[..., 0] + (a.vy - b.vy) * n[..., 1]
    return gap, closing


def drac(closing: np.ndarray, gap: np.ndarray, min_gap: float) -> tuple[np.ndarray, np.ndarray]:
    """(d) Deceleration rate to avoid a crash, m/s^2.

    closing^2 / (2 * gap) when closing (> 0) and gap > 0, else 0  -> first return value `drac_raw`.
    `drac_floor` uses max(gap, min_gap) in the denominator and is also non-zero when the footprints
    already overlap, so it never divides by zero; this is the value used for conflict detection.
    Assumes the follower brakes at constant deceleration to match speed exactly at contact.
    """
    closing, gap = np.asarray(closing, float), np.asarray(gap, float)
    pos = closing > 0
    raw = np.where(pos & (gap > 0), closing**2 / (2 * np.maximum(gap, _EPS)), 0.0)
    floored = np.where(pos, closing**2 / (2 * np.maximum(gap, min_gap)), 0.0)
    return raw, floored


def _half_extent(s: State, nx: np.ndarray, ny: np.ndarray) -> np.ndarray:
    """Half-width of rectangle `s` projected on the unit axis (nx, ny) (support function)."""
    c, sn = np.cos(s.h), np.sin(s.h)
    return s.l / 2 * np.abs(nx * c + ny * sn) + s.w / 2 * np.abs(-nx * sn + ny * c)


def ttc_2d(a: State, b: State, horizon: float) -> np.ndarray:
    """(b) 2-D time-to-collision, s: first time in [0, horizon] at which the footprints touch or overlap.

    Both vehicles keep their current velocity AND heading (rectangles translate, they do not rotate).
    Returns inf if they never touch within `horizon`. If the footprints already overlap, TTC is 0 when
    the overlap is deepening (relative velocity pushes further along the axis of least penetration)
    and inf when they are sliding apart or not moving relative to each other: padded class-default
    footprints overlap in dense traffic, and counting every such pair as a crash would be wrong.

    Constant-velocity assumption: pessimistic when the following vehicle will brake or the leader will
    accelerate (the encounter ends safely), optimistic when a vehicle will swerve or accelerate into
    the other (the projection misses a manoeuvre it has not started yet).
    """
    dx, dy = b.x - a.x, b.y - a.y
    rvx, rvy = b.vx - a.vx, b.vy - a.vy
    shape = np.broadcast(dx, dy, rvx, rvy, a.h, b.h, a.w, a.l, b.w, b.l).shape
    lo, hi = np.full(shape, -np.inf), np.full(shape, np.inf)
    depth, deepening = np.full(shape, np.inf), np.zeros(shape, dtype=bool)
    for ang in (a.h, a.h + np.pi / 2, b.h, b.h + np.pi / 2):
        nx, ny = np.cos(ang), np.sin(ang)
        s = _half_extent(a, nx, ny) + _half_extent(b, nx, ny)
        p, q = nx * dx + ny * dy, nx * rvx + ny * rvy
        moving = np.abs(q) > _EPS
        with np.errstate(divide="ignore", invalid="ignore"):
            t1, t2 = (-s - p) / q, (s - p) / q
        inside = np.abs(p) <= s
        lo = np.maximum(lo, np.where(moving, np.minimum(t1, t2), np.where(inside, -np.inf, np.inf)))
        hi = np.minimum(hi, np.where(moving, np.maximum(t1, t2), np.where(inside, np.inf, -np.inf)))
        d = s - np.abs(p)
        better = d < depth
        depth, deepening = np.where(better, d, depth), np.where(better, p * q < 0, deepening)
    already = (lo <= 0) & (hi >= 0)
    future = (lo > 0) & (hi >= lo) & (lo <= horizon)
    return np.where(already, np.where(deepening, 0.0, np.inf), np.where(future, lo, np.inf))


def approach_angle_deg(a: State, b: State) -> np.ndarray:
    """(f) Angle between the two headings, degrees in [0, 180]; 0 = same direction, 180 = head-on."""
    return np.degrees(np.abs(wrap_pi(a.h - b.h)))


def relative_speed(a: State, b: State) -> np.ndarray:
    """(f) |v_a - v_b|, m/s."""
    return np.hypot(a.vx - b.vx, a.vy - b.vy)


def lateral_clearance(
    a: State, b: State, same_direction_max_deg: float, lat_long_window_m: float
) -> tuple[np.ndarray, np.ndarray]:
    """(e) Lateral edge-to-edge clearance of `a` passing `b`, m, measured in b's frame.

    Applicable when the headings differ by at most `same_direction_max_deg` and a's longitudinal
    extent is within `lat_long_window_m` of b's (i.e. a is alongside b or about to be). Then
        clearance = max(0, |lateral offset of centres| - w_b/2 - lateral half-extent of a in b's frame)
    where a's lateral half-extent is (l_a |sin dh| + w_a |cos dh|) / 2. Returns (clearance, applicable);
    clearance is inf where not applicable. 0 means the footprints overlap laterally.
    """
    c, s = np.cos(b.h), np.sin(b.h)
    dx, dy = a.x - b.x, a.y - b.y
    lon, lat = dx * c + dy * s, -dx * s + dy * c
    dh = wrap_pi(a.h - b.h)
    cd, sd = np.abs(np.cos(dh)), np.abs(np.sin(dh))
    a_lon, a_lat = (a.l * cd + a.w * sd) / 2, (a.l * sd + a.w * cd) / 2
    ok = (np.abs(dh) <= np.radians(same_direction_max_deg)) & (np.abs(lon) <= a_lon + b.l / 2 + lat_long_window_m)
    clearance = np.maximum(np.abs(lat) - b.w / 2 - a_lat, 0.0)
    return np.where(ok, clearance, np.inf), ok


# ---------------------------------------------------------------------------------------------
# (c) Post-encroachment time on a raster
# ---------------------------------------------------------------------------------------------

_OFF = 1 << 20  # cell index offset so keys are non-negative
_SHIFT = 21


class Raster(NamedTuple):
    """Cells a track's footprint touched: sorted unique cell keys with first and last time of occupancy."""

    keys: np.ndarray
    first: np.ndarray
    last: np.ndarray


def rasterise_track(x, y, h, w, l, t, cell: float) -> Raster:  # noqa: E741
    """Cells (size `cell` m) whose centre lies inside the track's footprint at any sample time.

    x, y, h, t are the track's per-sample arrays; w, l are scalars. Footprints at consecutive samples
    overlap when speed*dt < length, so the union of samples covers the swept area; above that speed
    (about 25 m/s for a 2.5 m two-wheeler at 0.1 s) thin gaps can be missed. t must be ascending.
    """
    x, y, h, t = (np.asarray(v, float) for v in (x, y, h, t))
    r = int(np.ceil(0.5 * np.hypot(l, w) / cell)) + 1
    off = np.arange(-r, r + 1)
    ox, oy = np.meshgrid(off, off, indexing="ij")
    ox, oy = ox.ravel(), oy.ravel()
    ix0, iy0 = np.round(x / cell).astype(np.int64), np.round(y / cell).astype(np.int64)
    ix, iy = ix0[:, None] + ox[None, :], iy0[:, None] + oy[None, :]
    dx, dy = ix * cell - x[:, None], iy * cell - y[:, None]
    c, s = np.cos(h)[:, None], np.sin(h)[:, None]
    inside = (np.abs(dx * c + dy * s) <= l / 2) & (np.abs(-dx * s + dy * c) <= w / 2)
    rows = np.broadcast_to(np.arange(len(t))[:, None], inside.shape)[inside]
    keys = (ix[inside] + _OFF) * (1 << _SHIFT) + (iy[inside] + _OFF)
    if keys.size == 0:  # footprint smaller than a cell and never covering a cell centre
        empty = np.array([], dtype=np.int64)
        return Raster(empty, np.array([]), np.array([]))
    order = np.argsort(keys, kind="stable")  # stable: times stay ascending inside each cell
    keys, times = keys[order], t[rows[order]]
    start = np.r_[0, np.flatnonzero(np.diff(keys)) + 1]
    end = np.r_[start[1:], keys.size]
    return Raster(keys[start], times[start], times[end - 1])


def pet_from_rasters(
    ra: Raster, rb: Raster, dt: float, max_s: float, sample_correction: bool = True
) -> tuple[float, float, float]:
    """(c) Post-encroachment time of two tracks, s, plus the time window [lo, hi] in which it happens.

    For every cell both tracks occupied, with occupancy spans [first, last]: if A left before B
    arrived, PET_cell = B.first - A.last (or the mirror case). PET = the minimum non-negative value
    over shared cells (Allen et al. 1978 concept: time between the first road user leaving a conflict
    point and the second arriving). Cells whose occupancy spans overlap in time are NOT used: there
    the footprints coexisted, which is footprint overlap (reported as gap 0), not an encroachment gap.
    With `sample_correction` one sample step is subtracted, because both times are sampled: leaving
    is somewhere in (last, last+dt) and arriving in (first-dt, first), so the unbiased estimate is
    first - last - dt (floored at 0). Returns (inf, nan, nan) if no usable shared cell or PET > max_s.
    The window is [A.last, B.first] (or the mirror) of the minimising cell.
    """
    _, ia, ib = np.intersect1d(ra.keys, rb.keys, assume_unique=True, return_indices=True)
    if ia.size == 0:
        return np.inf, np.nan, np.nan
    a1, a2, b1, b2 = ra.first[ia], ra.last[ia], rb.first[ib], rb.last[ib]
    half = dt / 2
    a_first, b_first = a2 + half < b1, b2 + half < a1
    use = a_first | b_first
    if not use.any():
        return np.inf, np.nan, np.nan
    corr = dt if sample_correction else 0.0
    val = np.where(a_first, b1 - a2, a1 - b2)
    val = np.where(use, np.maximum(val - corr, 0.0), np.inf)
    lo = np.where(a_first, a2, b2)
    hi = np.where(a_first, b1, a1)
    i = int(np.argmin(val))
    if val[i] > max_s:
        return np.inf, np.nan, np.nan
    return float(val[i]), float(lo[i]), float(hi[i])
