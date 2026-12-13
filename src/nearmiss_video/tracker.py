"""ByteTrack-style multi-object tracker on ground-plane points (metres), re-implemented.

Why metres and points: after calibration every gate is physical (a two-wheeler cannot jump 3 m in
33 ms), and the detector gives centres, not boxes, so IoU is replaced by centre distance.

Per frame: predict every track with a constant-velocity Kalman filter using the real time step
(the clips have a variable frame rate); match high-score detections to all live tracks (Hungarian,
class-aware distance gates that widen while a track is unseen); offer low-score detections to the
tracks still unmatched (ByteTrack's second stage, which keeps tracks alive through partial
occlusion); start tentative tracks from unmatched high-score detections; confirm after `n_init`
hits; keep unseen tracks up to `max_lost_s` (a vehicle under a tree or a flyover keeps its id).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

# base association gate (m) per class; widened by `gate_growth_ms` per second unseen
GATE_M = {
    "two_wheeler": 1.5,
    "bicycle": 1.5,
    "pedestrian": 1.2,
    "three_wheeler": 2.0,
    "car": 2.5,
    "medium": 3.0,
    "heavy": 3.5,
    "bus": 3.5,
}


@dataclass
class TrackerConfig:
    # detections at or above: first-stage association and track birth. 0.30 is the best mean
    # two-wheeler F1 over the three clips' held-out sweeps (docs/VIDEO_EVALUATION.md); a new site
    # should set its own from a short labelled sample
    high: float = 0.30
    low: float = 0.15  # detections in [low, high): second stage only
    n_init: int = 3  # hits before a track is confirmed
    max_lost_s: float = 1.5
    gate_growth_ms: float = 3.0
    accel_sigma: float = 4.0  # m/s^2, Kalman process noise
    meas_sigma: float = 0.25  # m, detection position noise
    min_track_s: float = 1.0  # shorter confirmed tracks are dropped at the end


@dataclass
class Track:
    tid: int
    x: np.ndarray  # state [x, y, vx, vy]
    P: np.ndarray
    t_last: float
    hits: int = 1
    confirmed: bool = False
    class_votes: dict = field(default_factory=dict)
    history: list = field(default_factory=list)  # (t, x, y, score) at matched frames (filtered)

    def vote(self, cls: str, score: float) -> None:
        self.class_votes[cls] = self.class_votes.get(cls, 0.0) + score

    @property
    def vtype(self) -> str:
        return max(self.class_votes, key=self.class_votes.get)


class Tracker:
    def __init__(self, cfg: TrackerConfig | None = None):
        self.cfg = cfg or TrackerConfig()
        self.tracks: list[Track] = []
        self.finished: list[Track] = []
        self.next_id = 1
        self.t = None

    # -------------------------------------------------------------------------------- Kalman
    def _predict(self, tr: Track, t: float) -> tuple[np.ndarray, np.ndarray]:
        dt = max(t - tr.t_last, 0.0)
        F = np.eye(4)
        F[0, 2] = F[1, 3] = dt
        q = self.cfg.accel_sigma**2
        G = np.array([[dt**2 / 2, 0], [0, dt**2 / 2], [dt, 0], [0, dt]])
        return F @ tr.x, F @ tr.P @ F.T + q * G @ G.T

    def _update(self, tr: Track, t: float, z: np.ndarray, cls: str, score: float) -> None:
        x, P = self._predict(tr, t)
        H = np.zeros((2, 4))
        H[0, 0] = H[1, 1] = 1.0
        R = np.eye(2) * self.cfg.meas_sigma**2
        S = H @ P @ H.T + R
        K = P @ H.T @ np.linalg.inv(S)
        tr.x = x + K @ (z - H @ x)
        tr.P = (np.eye(4) - K @ H) @ P
        tr.t_last = t
        tr.hits += 1
        tr.vote(cls, score)
        if tr.hits >= self.cfg.n_init:
            tr.confirmed = True
        tr.history.append((t, float(tr.x[0]), float(tr.x[1]), score))

    def _new(self, t: float, z: np.ndarray, cls: str, score: float) -> None:
        P = np.diag([self.cfg.meas_sigma**2, self.cfg.meas_sigma**2, 15.0**2, 15.0**2])
        tr = Track(self.next_id, np.array([z[0], z[1], 0.0, 0.0]), P, t)
        tr.vote(cls, score)
        tr.history.append((t, float(z[0]), float(z[1]), score))
        self.next_id += 1
        self.tracks.append(tr)

    # ---------------------------------------------------------------------------- association
    def _match(self, tracks: list[Track], preds: list[np.ndarray], det_xy, det_cls, t) -> list[tuple[int, int]]:
        if not tracks or len(det_xy) == 0:
            return []
        P = np.array([p[:2] for p in preds])
        cost = np.linalg.norm(P[:, None, :] - det_xy[None, :, :], axis=2)
        gate = np.array(
            [
                [
                    max(GATE_M.get(tr.vtype, 2.5), GATE_M.get(c, 2.5)) + self.cfg.gate_growth_ms * max(t - tr.t_last, 0)
                    for c in det_cls
                ]
                for tr in tracks
            ]
        )
        big = 1e6
        c2 = np.where(cost <= gate, cost, big)
        r, c = linear_sum_assignment(c2)
        return [(i, j) for i, j in zip(r, c, strict=True) if c2[i, j] < big]

    def step(self, t: float, det_xy: np.ndarray, det_cls: list[str], det_score: np.ndarray) -> None:
        """One frame: detections in metres (n, 2), class names, scores."""
        det_xy = np.asarray(det_xy, float).reshape(-1, 2)
        det_score = np.asarray(det_score, float)
        hi = np.flatnonzero(det_score >= self.cfg.high)
        lo = np.flatnonzero((det_score >= self.cfg.low) & (det_score < self.cfg.high))
        preds = [self._predict(tr, t)[0] for tr in self.tracks]

        m1 = self._match(self.tracks, preds, det_xy[hi], [det_cls[i] for i in hi], t)
        used_t = {i for i, _ in m1}
        for i, j in m1:
            k = hi[j]
            self._update(self.tracks[i], t, det_xy[k], det_cls[k], det_score[k])
        used_hi = {j for _, j in m1}

        # low-score detections only extend confirmed tracks: a tentative track must earn its
        # confirmation from high-score hits, or texture on verges and footpaths (dense low-score
        # peaks) confirms a track born from a single high-score blip
        rest = [i for i in range(len(self.tracks)) if i not in used_t and self.tracks[i].confirmed]
        m2 = self._match(
            [self.tracks[i] for i in rest], [preds[i] for i in rest], det_xy[lo], [det_cls[i] for i in lo], t
        )
        for a, j in m2:
            k = lo[j]
            self._update(self.tracks[rest[a]], t, det_xy[k], det_cls[k], det_score[k])

        for j, k in enumerate(hi):
            if j not in used_hi:
                self._new(t, det_xy[k], det_cls[k], det_score[k])

        alive = []
        for tr in self.tracks:
            unseen = t - tr.t_last
            if not tr.confirmed and unseen > 0 and tr.hits < self.cfg.n_init and unseen > 0.3:
                continue  # tentative track that missed: discard (ByteTrack drops unconfirmed misses)
            if unseen > self.cfg.max_lost_s:
                self.finished.append(tr)
            else:
                alive.append(tr)
        self.tracks = alive
        self.t = t

    def result(self) -> list[Track]:
        """Confirmed tracks lasting at least min_track_s (call after the last frame)."""
        out = [tr for tr in self.finished + self.tracks if tr.confirmed]
        return [tr for tr in out if tr.history[-1][0] - tr.history[0][0] >= self.cfg.min_track_s]
