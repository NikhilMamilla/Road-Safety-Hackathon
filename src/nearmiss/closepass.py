"""Two-wheeler close-pass profile from the events table.

Population: events involving a two-wheeler where a lateral clearance was measured (a same-direction pass
while the footprints were alongside; see METRICS.md). This is the distribution among DETECTED EVENTS,
not among all overtakes in the video. The 0.5 m and 1.0 m thresholds are uncalibrated analyst choices.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from nearmiss.config import ClosePassCfg


def passed_type(events: pd.DataFrame) -> np.ndarray:
    """The other road user in a two-wheeler pass (two_wheeler when both are two-wheelers)."""
    a, b = events["a_type"].to_numpy(object), events["b_type"].to_numpy(object)
    return np.where(a == "two_wheeler", b, a)


def speed_band_labels(edges: tuple[float, ...]) -> list[str]:
    return [f"{lo:g}-{hi:g}" for lo, hi in zip(edges[:-1], edges[1:], strict=True)] + [f">={edges[-1]:g}"]


def _hist(v: np.ndarray, edges: np.ndarray) -> dict:
    counts = np.histogram(v[v < edges[-1]], edges)[0] if v.size else np.zeros(len(edges) - 1, int)
    return {"counts": [int(c) for c in counts], "n_above_last_edge": int((v >= edges[-1]).sum()), "n": int(v.size)}


def closepass_profile(events: pd.DataFrame, cfg: ClosePassCfg) -> dict:
    lat = events["lateral_clearance_min_m"].to_numpy(float)
    sel = events["involves_two_wheeler"].to_numpy(bool) & np.isfinite(lat)
    ev = events[sel]
    v = lat[sel]
    edges = np.asarray(cfg.bins_m, float)
    ptype = passed_type(ev)
    bands = np.asarray(cfg.speed_bands_ms, float)
    band_idx = np.clip(np.searchsorted(bands, ev["rel_speed_at_ttc_min_ms"].to_numpy(float), side="right") - 1, 0, None)
    labels = speed_band_labels(cfg.speed_bands_ms)
    thr = list(cfg.thresholds_m)

    def below(mask: np.ndarray) -> dict:
        return {f"{t:g}": int((v[mask] < t).sum()) for t in thr}

    ctypes = sorted(set(ev["conflict_type"]))
    return {
        "population": "two-wheeler events with a measured lateral clearance (detected events, not all passes)",
        "thresholds_m": thr,
        "thresholds_note": "uncalibrated analyst thresholds",
        "bins_m": [float(e) for e in edges],
        "speed_bands_ms": labels,
        "speed_note": "relative speed at the event's reference timestep (minimum TTC, else minimum gap)",
        "n_passes": int(v.size),
        "histogram": _hist(v, edges),
        "below_threshold": below(np.ones(v.size, bool)),
        "by_passed_type": {
            t: {"histogram": _hist(v[ptype == t], edges), "below_threshold": below(ptype == t)}
            for t in sorted(set(ptype))
        },
        "by_speed_band": {
            lab: {"histogram": _hist(v[band_idx == i], edges), "below_threshold": below(band_idx == i)}
            for i, lab in enumerate(labels)
        },
        "by_conflict_type": {c: below(ev["conflict_type"].to_numpy(object) == c) for c in ctypes},
    }
