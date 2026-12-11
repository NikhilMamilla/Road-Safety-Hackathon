"""Candidate vehicle pairs: who is close enough to each other, at each timestep, to be worth measuring."""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from nearmiss.config import PairsCfg


class PairSet(NamedTuple):
    """Pair-timesteps as row indices into the kinematics table, plus bookkeeping counts.

    Role convention: a is the two_wheeler if exactly one is; otherwise the lower track_id.
    """

    ia: np.ndarray
    ib: np.ndarray
    stats: dict


def generate_pairs(
    kin: pd.DataFrame, cfg: PairsCfg | None = None, suspect_ids: Iterable[int] = (), dt: float = 0.1
) -> PairSet:
    """All pairs of vehicles whose centres are within `pair_radius_m` at the same timestep.

    A KD-tree is built per time chunk over (x, y, k * spacing) where spacing exceeds twice the radius,
    so points from different timesteps can never be neighbours: one query covers all timesteps in the
    chunk. Filters are applied in order and counted in `stats` (each count is pairs removed at that
    stage, not already removed earlier):
      1. unless all_pairs, at least one two_wheeler;
      2. either vehicle stationary with no earlier moving heading (exclude_unreliable_heading);
      3. either track in `suspect_ids` (exclude_id_switch_tracks).
    """
    cfg = cfg or PairsCfg()
    k = kin["k"].to_numpy()
    ids = kin["track_id"].to_numpy()
    xs, ys = kin["xs"].to_numpy(), kin["ys"].to_numpy()
    two = (kin["vtype"] == "two_wheeler").to_numpy()
    unreliable = (kin["stationary"] & ~kin["heading_reliable"]).to_numpy()
    suspect = np.isin(ids, np.fromiter(suspect_ids, dtype=ids.dtype)) if cfg.exclude_id_switch_tracks else None

    order = np.argsort(k, kind="stable")
    k_sorted = k[order]
    chunk_steps = max(int(round(cfg.chunk_s / dt)), 1)
    edges = np.arange(k_sorted[0], k_sorted[-1] + chunk_steps + 1, chunk_steps)
    bounds = np.searchsorted(k_sorted, edges)
    spacing = 4.0 * cfg.pair_radius_m

    stats = dict.fromkeys(
        ["pairs_within_radius", "excluded_no_two_wheeler", "excluded_unreliable_heading", "excluded_id_switch", "kept"],
        0,
    )
    out_a: list[np.ndarray] = []
    out_b: list[np.ndarray] = []
    for lo, hi in zip(bounds[:-1], bounds[1:], strict=True):
        if hi - lo < 2:
            continue
        rows = order[lo:hi]
        pts = np.column_stack([xs[rows], ys[rows], (k[rows] - k[rows[0]]) * spacing])
        pr = cKDTree(pts).query_pairs(cfg.pair_radius_m, output_type="ndarray")
        i, j = rows[pr[:, 0]], rows[pr[:, 1]]
        stats["pairs_within_radius"] += len(i)
        stages = (
            ("excluded_no_two_wheeler", None if cfg.all_pairs else lambda i, j: ~(two[i] | two[j])),
            (
                "excluded_unreliable_heading",
                (lambda i, j: unreliable[i] | unreliable[j]) if cfg.exclude_unreliable_heading else None,
            ),
            ("excluded_id_switch", (lambda i, j: suspect[i] | suspect[j]) if suspect is not None else None),
        )
        for name, rule in stages:
            if rule is not None:
                drop = rule(i, j)  # evaluated on what survived the earlier stages
                stats[name] += int(drop.sum())
                i, j = i[~drop], j[~drop]
        # roles: a = the two-wheeler if exactly one is, else the lower track id
        swap = (two[j] & ~two[i]) | ((two[i] == two[j]) & (ids[i] > ids[j]))
        out_a.append(np.where(swap, j, i).astype(np.int32))
        out_b.append(np.where(swap, i, j).astype(np.int32))

    ia = np.concatenate(out_a) if out_a else np.array([], dtype=np.int32)
    ib = np.concatenate(out_b) if out_b else np.array([], dtype=np.int32)
    o = np.lexsort((ib, ia, k[ia]))  # deterministic order: time, then rows
    ia, ib = ia[o], ib[o]
    stats["kept"] = len(ia)
    return PairSet(ia, ib, stats)
