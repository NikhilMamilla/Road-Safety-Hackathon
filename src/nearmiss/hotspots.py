"""Spatial hotspot grid and the longitudinal risk profile along the road.

Events are placed at their (x, y): the midpoint of the two vehicles' centres at the reference timestep.
Headline = events involving a two-wheeler; `all_*` columns repeat the counts over every event.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from nearmiss.config import HotspotsCfg
from nearmiss.exposure import is_close_pass


@dataclass(frozen=True)
class Grid:
    x0: float
    y0: float
    cell: float
    nx: int
    ny: int

    @classmethod
    def from_tracks(cls, tracks: pd.DataFrame, cell: float) -> Grid:
        x0 = math.floor(tracks["x"].min() / cell) * cell
        y0 = math.floor(tracks["y"].min() / cell) * cell
        nx = int(math.floor((tracks["x"].max() - x0) / cell)) + 1
        ny = int(math.floor((tracks["y"].max() - y0) / cell)) + 1
        return cls(float(x0), float(y0), float(cell), nx, ny)

    def index(self, x, y) -> np.ndarray:
        """Flat cell index (ix * ny + iy), clipped to the grid."""
        ix = np.clip(np.floor((np.asarray(x, float) - self.x0) / self.cell).astype(np.int64), 0, self.nx - 1)
        iy = np.clip(np.floor((np.asarray(y, float) - self.y0) / self.cell).astype(np.int64), 0, self.ny - 1)
        return ix * self.ny + iy


@dataclass(frozen=True)
class Axis:
    """Dominant flow axis: s = (p - origin) . direction, in metres."""

    origin: tuple[float, float]
    direction: tuple[float, float]
    s_min: float
    s_max: float

    @classmethod
    def from_tracks(cls, tracks: pd.DataFrame) -> Axis:
        xy = tracks[["x", "y"]].to_numpy(float)
        c = xy.mean(axis=0)
        _, vec = np.linalg.eigh(np.cov((xy - c).T))
        u = vec[:, -1]  # principal eigenvector
        if u[0] < 0 or (abs(u[0]) < 1e-12 and u[1] < 0):  # sign convention: +x (else +y)
            u = -u
        s = (xy - c) @ u
        return cls((float(c[0]), float(c[1])), (float(u[0]), float(u[1])), float(s.min()), float(s.max()))

    def project(self, x, y) -> np.ndarray:
        return (np.asarray(x, float) - self.origin[0]) * self.direction[0] + (
            np.asarray(y, float) - self.origin[1]
        ) * self.direction[1]


def severity_weight(events: pd.DataFrame, weights: dict[str, float]) -> np.ndarray:
    return events["severity"].map(weights).fillna(0.0).to_numpy(float)


def cell_scores(events: pd.DataFrame, grid: Grid, weights: dict[str, float]) -> pd.Series:
    """Severity-weighted score per flat cell index over the given events (headline subset is the caller's)."""
    if len(events) == 0:
        return pd.Series(dtype=float)
    idx = grid.index(events["x"], events["y"])
    return pd.Series(severity_weight(events, weights)).groupby(idx).sum()


def rank_desc(score: pd.Series, tiebreak: pd.Series | None = None) -> pd.Series:
    """1 = highest score; ties broken by `tiebreak` (desc) then by index (asc). Deterministic."""
    df = pd.DataFrame({"s": score, "t": tiebreak if tiebreak is not None else 0.0, "i": score.index})
    order = df.sort_values(["s", "t", "i"], ascending=[False, False, True], kind="stable").index
    return pd.Series(np.arange(1, len(order) + 1), index=order).reindex(score.index)


def coverage(tracks: pd.DataFrame, grid: Grid, dt: float) -> pd.DataFrame:
    """Per cell: track_seconds (time spent in the cell, all vehicles) and passes (distinct tracks seen)."""
    idx = grid.index(tracks["x"], tracks["y"])
    df = pd.DataFrame({"cell": idx, "tid": tracks["track_id"].to_numpy()})
    return pd.DataFrame(
        {
            "track_seconds": df.groupby("cell").size() * dt,
            "passes": df.drop_duplicates().groupby("cell").size(),
        }
    )


def _counts(events: pd.DataFrame, key: np.ndarray, weights: dict, close_m: float) -> pd.DataFrame:
    sev = events["severity"].to_numpy(object)
    df = pd.DataFrame(
        {
            "key": key,
            "n_events": 1,
            "n_serious": sev == "serious",
            "n_moderate": sev == "moderate",
            "n_close_pass": is_close_pass(events, close_m),
            "score": severity_weight(events, weights),
        }
    )
    return df.groupby("key").sum().astype({"n_serious": int, "n_moderate": int, "n_close_pass": int})


def hotspot_cells(
    events: pd.DataFrame, tracks: pd.DataFrame, cfg: HotspotsCfg, close_m: float, dt: float, grid: Grid | None = None
) -> tuple[pd.DataFrame, Grid]:
    """One row per cell that holds at least one event (any pair). Headline columns count two-wheeler events.

    rank: by headline score (ties: more serious first, then cell id). rank_per_100_passes: among cells with
    at least cfg.min_passes passes. Cells without headline events have score 0 and no rank.
    """
    grid = grid or Grid.from_tracks(tracks, cfg.cell_m)
    tw = events[events["involves_two_wheeler"].to_numpy(bool)]
    head = _counts(tw, grid.index(tw["x"], tw["y"]), cfg.weights, close_m)
    allc = _counts(events, grid.index(events["x"], events["y"]), cfg.weights, close_m)
    cells = allc[["n_events", "score"]].rename(columns={"n_events": "all_n_events", "score": "all_score"})
    cells = cells.join(head, how="left").fillna(0)
    cells = cells.join(coverage(tracks, grid, dt), how="left").fillna(0)
    for c in ("n_events", "n_serious", "n_moderate", "n_close_pass", "all_n_events", "passes"):
        cells[c] = cells[c].astype(int)
    cells["score_per_100_passes"] = np.where(
        cells["passes"] >= max(cfg.min_passes, 1), 100.0 * cells["score"] / cells["passes"].clip(lower=1), np.nan
    )
    has = cells["score"] > 0
    cells["rank"] = pd.Series(pd.NA, index=cells.index, dtype="Int64")
    cells.loc[has, "rank"] = rank_desc(cells.loc[has, "score"], cells.loc[has, "n_serious"]).astype("Int64")
    ok = has & cells["score_per_100_passes"].notna()
    cells["rank_per_100_passes"] = pd.Series(pd.NA, index=cells.index, dtype="Int64")
    cells.loc[ok, "rank_per_100_passes"] = rank_desc(
        cells.loc[ok, "score_per_100_passes"], cells.loc[ok, "n_serious"]
    ).astype("Int64")
    ix, iy = np.divmod(cells.index.to_numpy(), grid.ny)
    cells.insert(0, "ix", ix)
    cells.insert(1, "iy", iy)
    cells.insert(2, "x_min", grid.x0 + ix * grid.cell)
    cells.insert(3, "y_min", grid.y0 + iy * grid.cell)
    cells.index.name = "cell"
    return cells.sort_values(["rank", "ix", "iy"], na_position="last", kind="stable"), grid


def longitudinal_profile(
    events: pd.DataFrame, tracks: pd.DataFrame, cfg: HotspotsCfg, close_m: float, axis: Axis | None = None
) -> tuple[pd.DataFrame, Axis]:
    """Risk along the road: segments of cfg.segment_m along the dominant flow axis, every segment listed."""
    axis = axis or Axis.from_tracks(tracks)
    seg = cfg.segment_m
    s0 = math.floor(axis.s_min / seg) * seg
    n = int(math.floor((axis.s_max - s0) / seg)) + 1

    def key(x, y):
        return np.clip(np.floor((axis.project(x, y) - s0) / seg).astype(np.int64), 0, n - 1)

    tw = events[events["involves_two_wheeler"].to_numpy(bool)]
    prof = pd.DataFrame(index=pd.RangeIndex(n, name="segment"))
    prof = prof.join(_counts(tw, key(tw["x"], tw["y"]), cfg.weights, close_m)).fillna(0)
    prof["all_n_events"] = pd.Series(key(events["x"], events["y"])).value_counts().reindex(prof.index, fill_value=0)
    tk = pd.DataFrame({"seg": key(tracks["x"], tracks["y"]), "tid": tracks["track_id"].to_numpy()})
    prof["passes"] = tk.drop_duplicates().groupby("seg").size().reindex(prof.index, fill_value=0)
    for c in ("n_events", "n_serious", "n_moderate", "n_close_pass", "all_n_events", "passes"):
        prof[c] = prof[c].astype(int)
    prof["score_per_100_passes"] = np.where(
        prof["passes"] >= max(cfg.min_passes, 1), 100.0 * prof["score"] / prof["passes"].clip(lower=1), np.nan
    )
    prof.insert(0, "s_start_m", s0 + prof.index.to_numpy() * seg)
    prof.insert(1, "s_end_m", prof["s_start_m"] + seg)
    return prof, axis
