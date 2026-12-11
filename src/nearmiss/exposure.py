"""Exposure normalisation: how much traffic produced the events of a site."""

from __future__ import annotations

import numpy as np
import pandas as pd

SERIOUS_MODERATE = ("serious", "moderate")


def is_close_pass(events: pd.DataFrame, threshold_m: float) -> np.ndarray:
    """Event's minimum lateral clearance (two-wheeler passes only, else inf) is below the threshold."""
    return (events["lateral_clearance_min_m"].to_numpy(float) < threshold_m) & events["involves_two_wheeler"].to_numpy(
        bool
    )


def exposure(tracks: pd.DataFrame, events: pd.DataFrame, close_pass_m: float, dt: float = 0.1) -> dict:
    """Per-site exposure and rates. Headline events = events involving a two-wheeler.

    vehicle_hours = sum of every track's observed time; rates per 1,000 two-wheeler tracks use the number
    of unique two-wheeler track ids (one track = one two-wheeler seen crossing the scene once, as far as
    the tracker kept its id).
    """
    per = tracks.groupby("track_id", sort=True)["vtype"].first()
    duration_s = float(tracks["t"].max() - tracks["t"].min())
    n_tw = int((per == "two_wheeler").sum())
    tw = events[events["involves_two_wheeler"].to_numpy(bool)]
    n_sm = int(tw["severity"].isin(SERIOUS_MODERATE).sum())
    n_close = int(is_close_pass(tw, close_pass_m).sum())
    hours = duration_s / 3600 if duration_s > 0 else float("nan")
    per_1000 = (lambda n: 1000.0 * n / n_tw) if n_tw else (lambda n: None)
    return {
        "duration_s": duration_s,
        "n_tracks": int(per.size),
        "n_two_wheelers": n_tw,
        "counts_by_vtype": {k: int(v) for k, v in per.value_counts().sort_index().items()},
        "vehicle_hours": float(len(tracks) * dt / 3600),
        "n_events": len(tw),
        "n_events_all": len(events),
        "n_serious_moderate": n_sm,
        "n_close_passes": n_close,
        "events_per_hour": len(tw) / hours,
        "events_all_per_hour": len(events) / hours,
        "serious_moderate_per_1000_two_wheelers": per_1000(n_sm),
        "close_passes_per_1000_two_wheelers": per_1000(n_close),
    }
